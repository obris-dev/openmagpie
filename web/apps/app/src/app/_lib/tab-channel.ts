/** Word between this app's tabs, one named channel per kind of news (a saved
 * webhook, a saved signal, a connection). A BroadcastChannel: same origin, no
 * server. Where the browser has none, nothing is said or heard; each page
 * also reads again when its tab is shown, which catches what wasn't said. */
export function tabChannel<T>(name: string): {
  /** Tell the other tabs. */
  announce: (news: T) => void;
  /** Hear the other tabs; returns the way to stop. */
  on: (heard: (news: T) => void) => () => void;
} {
  return {
    announce(news) {
      if (typeof BroadcastChannel === "undefined") return;
      const channel = new BroadcastChannel(name);
      channel.postMessage(news);
      channel.close();
    },
    on(heard) {
      if (typeof BroadcastChannel === "undefined") return () => {};
      const channel = new BroadcastChannel(name);
      channel.onmessage = (event: MessageEvent<T>) => heard(event.data);
      return () => channel.close();
    },
  };
}
