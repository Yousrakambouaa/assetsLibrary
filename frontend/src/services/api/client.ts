import { env } from '@/app/env';
import type { ValidationIssue } from '@/types/api';

export type ErrorKind = 'network' | 'timeout' | 'http' | 'validation' | 'protocol';
export class ApiError extends Error {
  readonly kind: ErrorKind;
  readonly status?: number;
  readonly issues: ValidationIssue[];
  readonly packageId?: string;
  constructor(
    message: string,
    kind: ErrorKind,
    status?: number,
    issues: ValidationIssue[] = [],
    packageId?: string,
  ) {
    super(message);
    this.name = 'ApiError';
    this.kind = kind;
    this.status = status;
    this.issues = issues;
    this.packageId = packageId;
  }
}
export type QueryValue = string | number | boolean | null | undefined;
export interface RequestOptions {
  signal?: AbortSignal;
  params?: object;
  method?: 'GET' | 'POST';
  body?: FormData | object;
  timeoutMs?: number;
  onUploaded?: () => void;
  importRequest?: boolean;
}

/** Retains false, zero and empty extensions. URLSearchParams encodes literal search phrases. */
export function queryString(parameters: object = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(parameters) as [string, QueryValue][]) {
    if (value !== undefined && value !== null) query.set(key, String(value));
  }
  return query.toString();
}

function submitUpload(url: string, body: FormData, signal: AbortSignal, uploaded: () => void) {
  return new Promise<{ ok: boolean; status: number; text: () => string }>((resolve, reject) => {
    if (signal.aborted) {
      reject(signal.reason);
      return;
    }
    const request = new XMLHttpRequest();
    const abort = () => request.abort();
    request.open('POST', url);
    request.setRequestHeader('Accept', 'application/json');
    request.upload.addEventListener('load', uploaded, { once: true });
    request.onload = () =>
      resolve({
        ok: request.status >= 200 && request.status < 300,
        status: request.status,
        text: () => request.responseText,
      });
    request.onerror = () => reject(new Error('Upload connection interrupted.'));
    request.onabort = () => reject(signal.reason);
    request.onloadend = () => signal.removeEventListener('abort', abort);
    signal.addEventListener('abort', abort, { once: true });
    request.send(body);
  });
}

export function createApiClient(baseUrl: string) {
  const root = baseUrl.replace(/\/+$/, '');
  return async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    if (!path.startsWith('/') || path.startsWith('//') || path.includes('://'))
      throw new Error('Use an API-relative path.');
    const controller = new AbortController();
    const abort = () => controller.abort(options.signal?.reason);
    if (options.signal?.aborted) abort();
    else options.signal?.addEventListener('abort', abort, { once: true });
    let timedOut = false;
    const timeout = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, options.timeoutMs ?? 30_000);
    const query = queryString(options.params);
    try {
      const multipart = options.body instanceof FormData;
      const url = `${root}${path}${query ? `?${query}` : ''}`;
      const response =
        options.onUploaded && options.body instanceof FormData
          ? await submitUpload(url, options.body, controller.signal, options.onUploaded)
          : await fetch(url, {
              method: options.method ?? 'GET',
              signal: controller.signal,
              credentials: 'omit',
              headers: {
                Accept: 'application/json',
                ...(!multipart && options.body ? { 'Content-Type': 'application/json' } : {}),
              },
              body: options.body
                ? multipart
                  ? (options.body as FormData)
                  : JSON.stringify(options.body)
                : undefined,
            });
      const text = await response.text();
      let data: unknown;
      try {
        data = text ? JSON.parse(text) : undefined;
      } catch {
        /* Handled without exposing proxy HTML. */
      }
      if (!response.ok) {
        const payload = data && typeof data === 'object' ? (data as Record<string, unknown>) : {};
        const issues = Array.isArray(payload.detail)
          ? payload.detail
              .filter(
                (item): item is ValidationIssue =>
                  !!item &&
                  typeof item === 'object' &&
                  Array.isArray(item.loc) &&
                  typeof item.msg === 'string' &&
                  typeof item.type === 'string',
              )
              .map(({ loc, msg, type }) => ({ loc, msg, type }))
          : [];
        const detail = typeof payload.detail === 'string' ? payload.detail : undefined;
        const message =
          options.importRequest && detail
            ? detail
            : response.status === 422
              ? 'Some request values are invalid. Check the filters and try again.'
              : response.status >= 500
                ? 'The library service is unavailable. Please try again shortly.'
                : detail || `The request could not be completed (HTTP ${response.status}).`;
        throw new ApiError(
          message,
          response.status === 422 ? 'validation' : 'http',
          response.status,
          issues,
          typeof payload.package_id === 'string' ? payload.package_id : undefined,
        );
      }
      if (data === undefined || data === null)
        throw new ApiError(
          'The library returned an empty or unreadable response.',
          'protocol',
          response.status,
        );
      return data as T;
    } catch (error) {
      if (options.signal?.aborted) throw error;
      if (timedOut)
        throw new ApiError('The library took too long to respond. Please try again.', 'timeout');
      if (error instanceof ApiError) throw error;
      throw new ApiError(
        'Cannot reach the library. Check that the backend is running and allows this frontend origin.',
        'network',
      );
    } finally {
      clearTimeout(timeout);
      options.signal?.removeEventListener('abort', abort);
    }
  };
}
export const apiRequest = createApiClient(env.apiBaseUrl);
export function apiErrorMessage(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : 'The request could not be completed. Please try again.';
}
