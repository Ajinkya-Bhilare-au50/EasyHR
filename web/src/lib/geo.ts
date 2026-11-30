export type Position = { latitude: number; longitude: number; accuracy: number };

/**
 * The device's current position, or null if it can't be had: no browser support, not HTTPS, the
 * person refused, or no fix within the timeout. Never throws, so a punch can always go ahead and
 * the server decides what a missing position means for the company's policy.
 */
export function currentPosition(timeoutMs = 10000): Promise<Position | null> {
  if (typeof navigator === "undefined" || !navigator.geolocation) return Promise.resolve(null);
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 30000 },
    );
  });
}

/** 85 m, 2.4 km */
export function fmtDistance(m: number) {
  return m < 1000 ? `${m} m` : `${(m / 1000).toFixed(1)} km`;
}
