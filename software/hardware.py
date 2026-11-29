"""Single-flight USB bridge for the SortLah newline firmware protocol.

Command IDs belong to this process: the supplied firmware has no wire IDs.
Never retry motion after an ambiguous reply, timeout, reset or disconnect.
"""
from collections import OrderedDict
import threading
import time
from uuid import uuid4

BIN_COMMANDS = {'deposit': 'SORT D', 'recyclables': 'SORT R', 'general': 'SORT G'}


def list_ports():
    try:
        from serial.tools.list_ports import comports
    except ImportError:
        return []
    return [{'device': p.device, 'description': p.description} for p in comports()]


class HardwareError(RuntimeError):
    pass


class ESP32Bridge:
    HEARTBEAT_TIMEOUT = 4.0
    MOTION_TIMEOUT = 20.0

    def __init__(self, serial_factory=None, clock=time.monotonic):
        self._factory = serial_factory
        self._clock = clock
        self._lock = threading.RLock()
        self._serial = None
        self._thread = None
        self._quit = threading.Event()
        self.session = None
        self.port = None
        self.hand = None
        self.flame = None
        self._hand_at = None
        self._clear_since = None
        self._last_rx = None
        self.fault = None
        self.pending = None
        self.commands = OrderedDict()

    def connect(self, port):
        with self._lock:
            if self._serial:
                raise HardwareError('Disconnect the current controller first.')
            factory = self._factory
            if factory is None:
                try:
                    from serial import Serial
                except ImportError as error:
                    raise HardwareError('Install requirements.txt to enable USB (pyserial).') from error
                factory = Serial
            try:
                self._serial = factory(port=port, baudrate=115200, timeout=.1, write_timeout=1)
            except OSError as error:
                raise HardwareError('Cannot open USB port. Close Arduino Serial Monitor and check the cable.') from error
            self.port = port
            self._connected_at = self._clock()
            self.session = uuid4().hex
            self.hand = self.flame = self._hand_at = self._clear_since = self._last_rx = None
            self.fault = self.pending = None
            self.commands.clear()
            self._quit = threading.Event()
            self._thread = threading.Thread(target=self._read_loop, args=(self._serial, self._quit), daemon=True)
            self._thread.start()
            # Heartbeats supply state even if USB opening resets the board.
            try:
                self._write('PING')
            except HardwareError:
                self.disconnect()
                raise
        return self.status()

    def _write(self, command):
        try:
            payload = (command + '\n').encode('ascii')
            if self._serial.write(payload) != len(payload):
                raise OSError('Partial USB write')
        except OSError as error:
            self._fail('USB write failed; movement outcome unknown. Reconnect and inspect the tray.')
            raise HardwareError(self.fault) from error

    def _finish(self, state, detail):
        if self.pending:
            self.pending.update(state=state, detail=detail)
            self.pending = None

    def _fail(self, reason, *, stop=False):
        self.fault = reason
        self._finish('error', reason)
        if stop and self._serial:
            try:
                self._write('STOP')
            except HardwareError:
                pass

    def _ready(self):
        now = self._clock()
        return bool(self._serial and not self.fault and not self.pending
                    and self._last_rx is not None and now - self._last_rx < self.HEARTBEAT_TIMEOUT
                    and self._hand_at is not None and now - self._hand_at < self.HEARTBEAT_TIMEOUT
                    and self.hand is False and self.flame is not True
                    and self._clear_since is not None and now - self._clear_since >= 1)

    def status(self):
        with self._lock:
            self._check_timeouts()
            return dict(connected=self._serial is not None, session=self.session, port=self.port,
                        ready=self._ready(), hand=self.hand, flame=self.flame,
                        fault=self.fault, busy=self.pending is not None,
                        commands=[dict(c) for c in self.commands.values()])

    def sort(self, category, session):
        with self._lock:
            self._check_timeouts()
            if session != self.session or not self._ready():
                raise HardwareError(self.fault or 'Controller not ready. Check USB, clear the IR sensor, and wait one second.')
            if category not in BIN_COMMANDS:
                raise HardwareError('This decision cannot move the tray.')
            return self._start(BIN_COMMANDS[category])

    def _start(self, command):
        entry = dict(id=uuid4().hex, command=command, state='moving', detail='Awaiting firmware completion.')
        self.commands[entry['id']] = entry
        while len(self.commands) > 20:
            self.commands.popitem(last=False)
        self.pending = entry
        self._started = self._clock()
        self._write(command)
        return dict(entry)

    def stop(self):
        with self._lock:
            if not self._serial:
                raise HardwareError('Controller is disconnected.')
            if self.pending and self.pending['command'] == 'STOP':
                return dict(self.pending)
            self._finish('cancelled', 'Cancelled by STOP; inspect the tray.')
            self.session = uuid4().hex  # invalidate every decision predating STOP
            return self._start('STOP')

    def disconnect(self):
        with self._lock:
            if self._serial is None:
                return
            if self.pending:
                try:
                    self._write('STOP')
                except HardwareError:
                    pass
            self._finish('cancelled', 'USB disconnected; completion unverified.')
            self._quit.set()
            serial, self._serial = self._serial, None
            self.session = None
            serial.close()
        # No join under the reader's lock.

    def _check_timeouts(self):
        now = self._clock()
        if self._serial and self._last_rx is None and now - self._connected_at >= 6 and not self.fault:
            self._fail('No ESP32 heartbeat. Check the port, baud rate and firmware; reconnect.')
        if self._serial and self._last_rx is not None and now - self._last_rx >= self.HEARTBEAT_TIMEOUT and not self.fault:
            self._fail('ESP32 heartbeat lost. Reconnect and inspect the tray.', stop=True)
        if self.pending and now - self._started >= self.MOTION_TIMEOUT:
            self._fail('Movement timed out; completion unknown. Reconnect and inspect the tray.', stop=True)

    def _receive(self, line):
        """Called only for complete lines, under the reader lock."""
        now = self._clock()
        if line == 'READY':
            if self._last_rx is not None:
                self._fail('ESP32 restarted. Reconnect and inspect the tray.', stop=True)
            self.hand = self.flame = self._hand_at = self._clear_since = None
            self._last_rx = now
        elif line == 'PONG':
            self._last_rx = now
        elif line in {'HAND 0', 'HAND 1'}:
            self._last_rx = self._hand_at = now
            present = line == 'HAND 1'
            if present:
                self._clear_since = None
            elif self.hand is not False:
                self._clear_since = now
            self.hand = present
            if present and self.pending and self.pending['command'] != 'STOP':
                self._fail('IR sensor interrupted movement. Reconnect after clearing the tray.', stop=True)
        elif line in {'FLAME 0', 'FLAME 1'}:
            self.flame = line == 'FLAME 1'
            if self.flame:
                self._fail('Flame alarm. Operator intervention required.', stop=True)
        elif line == 'LOCKED' or line.startswith('ERR '):
            self._fail('ESP32: ' + line + '. Reconnect after checking the tray.', stop=True)
        elif line.startswith('DONE '):
            if self.pending and line == 'DONE ' + self.pending['command']:
                self._finish('done', line + '; tray clearance must still be checked by camera.')
            elif line != 'DONE STOP' or not self.fault:
                self._fail('Unexpected completion reply. Reconnect and inspect the tray.', stop=True)

    def _read_loop(self, serial, quit_event):
        buffer = bytearray()
        try:
            while not quit_event.is_set():
                chunk = serial.read(256)
                with self._lock:
                    if serial is not self._serial:
                        return
                    buffer.extend(chunk)
                    while b'\n' in buffer:
                        line, _, rest = buffer.partition(b'\n')
                        buffer = bytearray(rest)
                        self._receive(line.decode('ascii', errors='replace').strip())
                    if len(buffer) > 512:
                        self._fail('Invalid USB framing. Reconnect.', stop=True)
                        buffer.clear()
                    self._check_timeouts()
        except OSError:
            with self._lock:
                if not quit_event.is_set() and serial is self._serial:
                    self._fail('USB disconnected; movement outcome unknown. Reconnect and inspect the tray.')


class DecisionTickets:
    """Short-lived, one-use server-side decisions. Browser never chooses a bin."""
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._tickets = {}

    def issue(self, result, session, *, local_count=None):
        decision = result.get('decision', {})
        obs = result.get('observation') or {}
        unavailable_fallback = (
            result.get('ai_available') is False and result.get('observation') is None
            and decision.get('rule') == 'no_ai' and decision.get('category') == 'general'
            and local_count is not None)
        identified_single = result.get('ai_available') is True and obs.get('item_count') == 1
        if (not session or not (identified_single or unavailable_fallback)
                or decision.get('action') != 'SORT' or decision.get('category') not in BIN_COMMANDS
                or identified_single and decision.get('n', 1) != 1
                or obs.get('hand_visible') or obs.get('hazard_visible') or obs.get('burning_visible')):
            return None
        with self._lock:
            now = self._clock()
            self._tickets = {k: v for k, v in self._tickets.items() if v[0] > now}
            if len(self._tickets) >= 100:
                self._tickets.pop(next(iter(self._tickets)))
            token = uuid4().hex
            self._tickets[token] = (now + 30, session, decision['category'])
            return token

    def execute(self, token, bridge):
        with self._lock:
            ticket = self._tickets.pop(token, None) if isinstance(token, str) else None
            if ticket is None or ticket[0] <= self._clock():
                raise HardwareError('Decision expired or already used. Take a fresh live capture.')
            return bridge.sort(ticket[2], ticket[1])
