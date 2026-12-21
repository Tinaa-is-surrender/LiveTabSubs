export type PageInfo = { title: string; channel: string; game: string };

// Runs inside the page: only the function body is sent, so it cannot use outer variables.
export function readPageInfo(): PageInfo {
  const text = (sel: string) => document.querySelector(sel)?.textContent?.trim() ?? '';
  const meta = (sel: string) => document.querySelector<HTMLMetaElement>(sel)?.content?.trim() ?? '';
  // YouTube keeps the first video's <meta> after in-page navigation, so visible elements come first.
  const yt = location.hostname.endsWith('youtube.com');
  const videoId = new URLSearchParams(location.search).get('v');
  const metaFresh = !yt || meta('meta[itemprop="identifier"]') === videoId;
  const cut = (s: string, n: number) => s.replace(/\s+/g, ' ').slice(0, n);
  return {
    title: cut(text('h1.ytd-watch-metadata') || (metaFresh ? meta('meta[property="og:title"]') : '') || document.title, 200),
    channel: cut(text('ytd-video-owner-renderer #channel-name a') || (metaFresh ? meta('meta[property="og:site_name"]') : ''), 100),
    game: cut(text('yt-video-attribute-view-model .ytVideoAttributeViewModelTitle'), 100),
  };
}

const isStr = (v: unknown, n: number) => typeof v === 'string' && v.length <= n;

export function isPageInfo(v: unknown): v is PageInfo {
  if (typeof v !== 'object' || v === null) return false;
  const o = v as Record<string, unknown>;
  return isStr(o.title, 200) && isStr(o.channel, 100) && isStr(o.game, 100);
}
