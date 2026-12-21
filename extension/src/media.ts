// Firefox mutes these elements for good when they are captured. null means safe.
// shortcut: a same-origin URL that redirects elsewhere is not detected
export function mediaBlocker(m: { src: string; cors: boolean; drm: boolean }, page: string): string | null {
  if (m.drm) return 'This video is DRM-protected, so its audio cannot be captured';
  if (!m.src || m.cors) return null;
  const u = new URL(m.src, page);
  if (u.protocol === 'data:' || u.origin === new URL(page).origin) return null;
  return 'Firefox does not share the audio of videos loaded from another site';
}
