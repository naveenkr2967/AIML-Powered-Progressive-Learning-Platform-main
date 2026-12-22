import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';
import { clearOfflineUserData, flushOfflineCompletions } from '../utils/offlineStore';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const syncLearnerStorage = useCallback((nextUser) => {
    if (nextUser && nextUser.user_id) {
      localStorage.setItem('autolearn_learner_id', nextUser.user_id);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem('autolearn_auth_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const res = await apiFetch('/api/auth/me');
      if (res && res.ok && res.user) {
        setUser(res.user);
        syncLearnerStorage(res.user);
        setLoading(false);
        return res.user;
      }
    } catch (err) {
      const isNetworkOrOffline =
        err?.offline ||
        err?.status === 0 ||
        err?.status === 503 ||
        (typeof navigator !== 'undefined' && !navigator.onLine);
      if (!isNetworkOrOffline) {
        localStorage.removeItem('autolearn_auth_token');
      }
    }
    setUser(null);
    setLoading(false);
    return null;
  }, [syncLearnerStorage]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    if (!user?.user_id) return undefined;
    const syncWhenOnline = () => {
      if (user.role === 'student') {
        flushOfflineCompletions(user.user_id, apiFetch).catch(() => {});
      }
    };
    window.addEventListener('online', syncWhenOnline);
    if (navigator.onLine) {
      syncWhenOnline();
    }
    return () => window.removeEventListener('online', syncWhenOnline);
  }, [user?.user_id, user?.role]);

  const login = async (email, password) => {
    const res = await apiFetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    if (res && res.ok && res.token) {
      localStorage.setItem('autolearn_auth_token', res.token);
      setUser(res.user);
      syncLearnerStorage(res.user);
    }
    return res;
  };

  const register = async ({ email, password, display_name, privacy_acknowledged, personalization_enabled }) => {
    const res = await apiFetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, display_name, privacy_acknowledged, personalization_enabled }),
    });
    if (res && res.ok && res.token) {
      localStorage.setItem('autolearn_auth_token', res.token);
      setUser(res.user);
      syncLearnerStorage(res.user);
    }
    return res;
  };

  const logout = async () => {
    const activeUserId = user?.user_id || localStorage.getItem('autolearn_learner_id');
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // Clear client token regardless
    }
    await clearOfflineUserData(activeUserId);
    localStorage.removeItem('autolearn_auth_token');
    localStorage.removeItem('autolearn_learner_id');
    sessionStorage.removeItem('autolearn_active_session');
    setUser(null);
  };

  const updatePrivacySettings = async (payload) => {
    const res = await apiFetch('/api/auth/privacy-settings', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res && res.ok && res.user) {
      setUser(res.user);
    }
    return res;
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser, updatePrivacySettings }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
