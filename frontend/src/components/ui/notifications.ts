export type Notice = {
  tone: 'success' | 'warning' | 'error';
  message: string;
  to?: string;
};

export const noticeEvent = 'arca:notice';

export function notifyUser(notice: Notice) {
  window.dispatchEvent(new CustomEvent<Notice>(noticeEvent, { detail: notice }));
}
