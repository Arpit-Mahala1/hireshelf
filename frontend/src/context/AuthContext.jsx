import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { auth } from '../api/endpoints';
import { setToken, setUnauthorizedHandler } from '../api/client';

const STORAGE_KEY = 'hireshelf.token';
export const AuthContext = createContext(null);

// sessionStorage keeps people signed in across a page refresh but not across browser
// sessions. The tradeoff against in-memory only is written up in docs/SECURITY.md.
const store = {
  read: () => window.sessionStorage.getItem(STORAGE_KEY),
  write: (value) => window.sessionStorage.setItem(STORAGE_KEY, value),
  clear: () => window.sessionStorage.removeItem(STORAGE_KEY),
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [restoring, setRestoring] = useState(() => Boolean(store.read()));
  const [sessionEnded, setSessionEnded] = useState(false);
  const [signedOut, setSignedOut] = useState(false);

  const clearSession = useCallback(() => {
    store.clear();
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSession();
      setSessionEnded(true);
    });
  }, [clearSession]);

  useEffect(() => {
    const saved = store.read();
    if (!saved) return;
    setToken(saved);
    auth
      .me()
      .then(setUser)
      .catch(clearSession)
      .finally(() => setRestoring(false));
  }, [clearSession]);

  const startSession = useCallback(({ access_token: accessToken, user: account }) => {
    store.write(accessToken);
    setToken(accessToken);
    setSessionEnded(false);
    setSignedOut(false);
    setUser(account);
    return account;
  }, []);

  const signIn = useCallback(
    async (email, password) => startSession(await auth.login(email, password)),
    [startSession],
  );

  const register = useCallback(
    async (email, password, role) => startSession(await auth.register(email, password, role)),
    [startSession],
  );

  const signOut = useCallback(async () => {
    try {
      await auth.logout();
    } catch {
      // Signing out locally still works if the server is unreachable.
    }
    setSignedOut(true);
    clearSession();
  }, [clearSession]);

  const value = useMemo(
    () => ({ user, restoring, sessionEnded, signedOut, signIn, register, signOut }),
    [user, restoring, sessionEnded, signedOut, signIn, register, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
