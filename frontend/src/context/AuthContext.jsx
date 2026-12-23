import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import {
  apiRequest,
  clearTokens,
  getRefreshToken,
  getToken,
  saveTokens,
} from '../api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(getToken());
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState('');

  useEffect(() => {
    const expire = () => {
      setToken(null);
      setUser(null);
      setSessionError('');
      setLoading(false);
    };
    window.addEventListener('rwandavote:session-expired', expire);

    const bootstrap = async () => {
      const currentToken = getToken();
      if (!currentToken) {
        setUser(null);
        setLoading(false);
        return;
      }

      try {
        const data = await apiRequest('/auth/me/', { method: 'GET' }, currentToken);
        setUser(data);
      } catch (error) {
        if (!getToken()) {
          clearTokens();
          setToken(null);
          setUser(null);
        } else {
          setSessionError(error.message || 'Unable to verify your session.');
        }
      } finally {
        setLoading(false);
      }
    };

    bootstrap();
    return () => window.removeEventListener('rwandavote:session-expired', expire);
  }, []);

  const reloadUser = async () => {
    setLoading(true);
    setSessionError('');
    try {
      const profile = await apiRequest('/auth/me/', { method: 'GET' });
      setUser(profile);
    } catch (error) {
      setSessionError(error.message || 'Unable to verify your session.');
    } finally {
      setLoading(false);
    }
  };

  const login = async ({ username, password }) => {
    const loginData = await apiRequest(
      '/auth/login/',
      {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      },
      null
    );

    if (loginData.mfa_required) return loginData;

    saveTokens(loginData.access, loginData.refresh);
    setToken(loginData.access);

    const profile = await apiRequest('/auth/me/', { method: 'GET' }, loginData.access);
    setUser(profile);
    return profile;
  };

  const completeLogin = async ({ challenge_id, code }) => {
    const loginData = await apiRequest(
      '/auth/login/verify/',
      {
        method: 'POST',
        body: JSON.stringify({ challenge_id, code }),
      },
      null
    );
    saveTokens(loginData.access, loginData.refresh);
    setToken(loginData.access);
    const profile = await apiRequest('/auth/me/', { method: 'GET' }, loginData.access);
    setUser(profile);
    return profile;
  };

  const register = async (formValues) => {
    const result = await apiRequest('/auth/register/', {
      method: 'POST',
      body: JSON.stringify(formValues),
    }, null);
    return result;
  };

  const logout = async () => {
    const refresh = getRefreshToken();
    const currentToken = getToken();

    try {
      if (refresh && currentToken) {
        await apiRequest(
          '/auth/logout/',
          {
            method: 'POST',
            body: JSON.stringify({ refresh }),
          },
          currentToken
        );
      }
    } catch {
      // Ignore logout API failures; clear local state anyway.
    } finally {
      clearTokens();
      setUser(null);
      setToken(null);
      setSessionError('');
    }
  };

  const value = useMemo(
    () => ({
      token,
      user,
      loading,
      sessionError,
      login,
      completeLogin,
      register,
      logout,
      reloadUser,
    }),
    [token, user, loading, sessionError]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return context;
}
