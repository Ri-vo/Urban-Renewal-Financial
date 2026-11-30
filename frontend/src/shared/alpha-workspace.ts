// Non-secret document identity; the HttpOnly cookie is the credential.
export function workspaceHeaders(headers?: HeadersInit): HeadersInit | undefined {
  const scope = typeof document === 'undefined' ? undefined :
    document.querySelector<HTMLMetaElement>('meta[name="peak-alpha-workspace"]')?.content;
  if (!scope) return headers;
  const result = new Headers(headers);
  result.set('X-Peak-Workspace-Scope', scope);
  return result;
}
