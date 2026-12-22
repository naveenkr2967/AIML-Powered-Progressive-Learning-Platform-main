export async function apiFetch(url, options = {}) {
  const envBase = process.env.REACT_APP_API_BASE_URL?.trim();
  const isDev = process.env.NODE_ENV === 'development';
  const useProxy = isDev && !envBase;

  const buildUrl = (targetUrl) => {
    if (/^https?:\/\//.test(targetUrl)) {
      return targetUrl;
    }
    if (useProxy) {
      // Use relative URL so React proxy handles it
      return targetUrl;
    }
    if (envBase) {
      return `${envBase}${targetUrl}`;
    }
    // Use relative same-origin API paths when served by Flask; fall back to :5001 only if served statically on :3000
    if (typeof window !== 'undefined' && window.location.port === '3000') {
      return `http://localhost:5001${targetUrl}`;
    }
    return targetUrl;
  };

  let response;
  const authToken = typeof window !== 'undefined' ? localStorage.getItem('autolearn_auth_token') : null;
  try {
    response = await fetch(buildUrl(url), {
      credentials: 'include',
      ...options,
      headers: {
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        ...(options.headers || {}),
      },
    });
  } catch (error) {
    const offlineErr = new Error(
      typeof navigator !== 'undefined' && !navigator.onLine
        ? 'You are currently offline.'
        : 'Cannot reach backend server. Start Python backend first on port 5001.'
    );
    offlineErr.offline = typeof navigator !== 'undefined' && !navigator.onLine;
    offlineErr.status = 0;
    throw offlineErr;
  }

  const rawText = await response.text();
  let data = null;
  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch {
      const cleaned = rawText.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
      if (cleaned.toLowerCase().startsWith('proxy error')) {
        throw new Error('React proxy could not reach the Flask backend. Run python app.py before npm start.');
      }
      const parseErr = new Error(cleaned || 'Server returned an invalid response.');
      parseErr.status = response.status;
      throw parseErr;
    }
  }

  if (!response.ok || (data && data.ok === false)) {
    const reqErr = new Error((data && data.error) || `Request failed with status ${response.status}`);
    reqErr.status = response.status;
    reqErr.offline = Boolean(data && data.offline);
    throw reqErr;
  }
  return data || { ok: response.ok };
}
