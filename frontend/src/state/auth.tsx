import React, { createContext, useContext, useEffect, useState } from 'react';
import client, { setAccessToken } from '../api/client';
import * as SecureStore from 'expo-secure-store';

interface User {
  _id: string;
  email: string;
  role: 'parent' | 'babysitter';
  name?: string;
  job?: string;
  phone?: string;
  location?: any;
}

interface AuthContextValue {
  token: string | null;
  role: 'parent' | 'babysitter' | null;
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  setUser: React.Dispatch<React.SetStateAction<User | null>>;
}

const AuthContext = createContext<AuthContextValue>({} as any);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [role, setRole] = useState<'parent' | 'babysitter' | null>(null);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    (async () => {
      const saved = await SecureStore.getItemAsync('auth');
      if (saved) {
        const { token: t, role: r } = JSON.parse(saved);
        setToken(t);
        setRole(r);
        setAccessToken(t);
        try {
          const me = await client.get('/profile/me');
          setUser(me.data);
        } catch {}
      }
    })();
  }, []);

  const login = async (email: string, password: string) => {
    const form = new URLSearchParams();
    form.append('username', email);
    form.append('password', password);
    const res = await client.post('/auth/login', form, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    const t = res.data.access_token as string;
    setToken(t);
    setAccessToken(t);
    const me = await client.get('/profile/me', { headers: { Authorization: `Bearer ${t}` } });
    const r = me.data.role as 'parent' | 'babysitter';
    setRole(r);
    setUser(me.data);
    await SecureStore.setItemAsync('auth', JSON.stringify({ token: t, role: r }));
  };

  const logout = async () => {
    setToken(null);
    setRole(null);
    setUser(null);
    setAccessToken(null);
    await SecureStore.deleteItemAsync('auth');
  };

  return (
    <AuthContext.Provider value={{ token, role, user, login, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);