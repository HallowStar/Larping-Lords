// Label hints select a phone bridge only after explicit user action.
// Every camera remains available through the standard device picker.
export function findPhoneCamera(devices) {
  const cameras = devices.filter(device => device.kind === 'videoinput' && device.deviceId);
  const camo = cameras.filter(device => /\bcamo\b/i.test(device.label));
  if (camo.length === 1) return camo[0];
  const phone = cameras.filter(device => /iphone|continuity camera|android|droidcam|iriun|epoccam/i.test(device.label));
  return camo.length === 0 && phone.length === 1 ? phone[0] : null;
}
