import React, { createContext, useContext, useState, useEffect, useCallback, ReactNode } from 'react';
import { supabase } from '../lib/supabase';
import { offlineDb } from '../services/offlineDb';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  status: 'active' | 'pending_approval' | 'rejected' | string;
  company_id: string | null;
  branch_id: string | null;
  company_name: string;
  branch_name: string;
  avatar_url?: string | null;
  created_at?: string;
  updated_at?: string;
}

interface AuthContextType {
  currentUser: UserProfile | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<UserProfile | null>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(() => {
    if (typeof localStorage === 'undefined') return null;
    try {
      const cached = localStorage.getItem('bistro_user');
      return cached ? JSON.parse(cached) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState<boolean>(true);

  // Helper to fetch full profile enriched with company and branch names
  const fetchFullProfile = useCallback(async (userId: string, userEmail?: string, metadataFullName?: string): Promise<UserProfile | null> => {
    try {
      let liveProfile: any = null;
      try {
        const { data: pData, error: pError } = await supabase
          .from('profiles')
          .select('*')
          .eq('id', userId)
          .single();
        if (!pError && pData) {
          liveProfile = pData;
        }
      } catch (err) {
        console.warn('[AuthContext] Notice querying profiles:', err);
      }

      // Si no se pudo obtener de profiles (por error RLS o inexistencia), consultar company_members
      const cleanEmail = (userEmail || '').toLowerCase().trim();
      let companyMemberData: any = null;
      if (!liveProfile || !liveProfile.role || liveProfile.role === 'pending') {
        try {
          const { data: cmData } = await supabase
            .from('company_members')
            .select('*')
            .or(`user_id.eq.${userId},email.ilike.${cleanEmail}`)
            .order('created_at', { ascending: false })
            .maybeSingle();
          if (cmData) {
            companyMemberData = cmData;
          }
        } catch (cmErr) {
          console.warn('[AuthContext] Notice querying company_members:', cmErr);
        }
      }

      // Consultar caché local de usuarios aprobados y asignaciones persistentes
      let localUserCache: any = null;
      if (typeof localStorage !== 'undefined') {
        try {
          const cachedUsersStr = localStorage.getItem('bistro_users_list');
          if (cachedUsersStr) {
            const cachedUsers = JSON.parse(cachedUsersStr);
            if (Array.isArray(cachedUsers)) {
              localUserCache = cachedUsers.find(
                (u: any) => u.id === userId || (cleanEmail && u.email?.toLowerCase().trim() === cleanEmail)
              );
            }
          }
        } catch {}
      }

      // Asignaciones conocidas en el negocio para sucursales
      const knownMembers: Record<string, { full_name: string; role: string; branch_id: string; branch_name: string }> = {
        'yaimarabtc@gmail.com': {
          full_name: 'Yaimara Betancourt',
          role: 'cajero',
          branch_id: 'branch-1792458194300-3i4l',
          branch_name: 'Cafeteria Calle A',
        },
        'yasserlemesmartin@gmail.com': {
          full_name: 'Yasser Lemes',
          role: 'cajero',
          branch_id: 'branch-1792458194300-3i4l',
          branch_name: 'Cafeteria Calle A',
        },
        'r.mesa0203@gmail.com': {
          full_name: 'Ramon Mesa (Dueño)',
          role: 'admin',
          branch_id: 'branch-main',
          branch_name: 'Almacén Central & Matriz',
        },
      };

      const known = knownMembers[cleanEmail];
      const isOwner = cleanEmail === 'r.mesa0203@gmail.com';

      // Priorizar nombre: profile.full_name > known.full_name > localUserCache > metadata > email
      const resolvedName =
        liveProfile?.full_name?.trim() ||
        known?.full_name ||
        localUserCache?.full_name ||
        localUserCache?.name ||
        metadataFullName?.trim() ||
        cleanEmail.split('@')[0] ||
        'Usuario';

      // Resolver rol y estado:
      // Si el usuario está activo en company_members, profiles o localUserCache con rol operativo, usarlo directamente
      const rawRole = (
        liveProfile?.role ||
        companyMemberData?.role ||
        localUserCache?.role ||
        known?.role ||
        ''
      ).toLowerCase().trim();

      const rawStatus = (
        liveProfile?.status ||
        companyMemberData?.status ||
        localUserCache?.status ||
        (known ? 'active' : '') ||
        ''
      ).toLowerCase().trim();

      const isPending = !isOwner && (rawRole === 'pending' || !rawRole || rawStatus === 'pending' || rawStatus === 'pending_approval');
      const effectiveRole = isOwner ? 'admin' : (isPending ? 'pending' : rawRole);
      const effectiveStatus = isPending ? 'pending_approval' : 'active';

      const resolvedBranchId = isPending
        ? null
        : (liveProfile?.branch_id ||
          localUserCache?.branch_id ||
          localUserCache?.assignedBranchId ||
          known?.branch_id ||
          (effectiveRole === 'admin' ? 'branch-main' : 'branch-1792458194300-3i4l'));

      const resolvedBranchName = isPending
        ? 'Pendiente de asignación'
        : (known?.branch_name ||
          (resolvedBranchId === 'branch-1792458194300-3i4l' ? 'Cafeteria Calle A' : 'Almacén Central & Matriz'));

      const full: UserProfile = {
        id: liveProfile?.id || userId,
        email: cleanEmail,
        full_name: resolvedName,
        role: effectiveRole,
        status: effectiveStatus,
        company_id: liveProfile?.company_id || 'biz-main',
        branch_id: resolvedBranchId,
        company_name: 'BistroConta Pro',
        branch_name: resolvedBranchName,
        avatar_url: liveProfile?.avatar_url,
        created_at: liveProfile?.created_at,
        updated_at: liveProfile?.updated_at,
      };

      // Save to local IndexedDB profiles for offline-first resilience
      try {
        await offlineDb.saveProfile({
          id: full.id,
          email: full.email,
          full_name: full.full_name,
          name: full.full_name,
          role: full.role,
          roleTitle: full.role === 'admin' ? 'Administrador' : full.role === 'cajero' ? 'Cajero' : full.role === 'cocina' ? 'Cocina' : full.role,
          company_id: full.company_id || 'biz-main',
          branch_id: full.branch_id,
          branch_name: full.branch_name,
          businessName: full.company_name,
          status: full.status,
          pin: '1234',
          updated_at: new Date().toISOString(),
        });
      } catch (idbErr) {
        console.warn('[AuthContext] Notice caching profile in offlineDb:', idbErr);
      }

      return full;
    } catch (err) {
      console.error('[AuthContext] Excepción en fetchFullProfile:', err);
      return null;
    }
  }, []);

  const refreshProfile = useCallback(async (): Promise<UserProfile | null> => {
    try {
      const { data: sessionData, error: sErr } = await supabase.auth.getSession();
      if (sErr || !sessionData?.session?.user) {
        // If offline and we have a cached user, retain it
        if (typeof navigator !== 'undefined' && !navigator.onLine && currentUser) {
          return currentUser;
        }
        setCurrentUser(null);
        if (typeof localStorage !== 'undefined') localStorage.removeItem('bistro_user');
        return null;
      }
      const user = sessionData.session.user;

      const metaName = (user.user_metadata?.full_name || user.user_metadata?.name || '') as string;
      const full = await fetchFullProfile(user.id, user.email, metaName);
      if (full) {
        setCurrentUser(full);
        if (typeof localStorage !== 'undefined') {
          localStorage.setItem('bistro_user', JSON.stringify(full));
          localStorage.setItem('bistro_tenant_id', full.company_id || 'biz-main');
          if (full.branch_id) {
            localStorage.setItem('active_branch_id', full.branch_id);
            localStorage.setItem('selected_branch_id', full.branch_id);
            localStorage.setItem('bistro_active_branch', full.branch_id);
          }
        }
      }
      return full;
    } catch (err) {
      console.error('[AuthContext] Error en refreshProfile:', err);
      return null;
    }
  }, [currentUser, fetchFullProfile]);

  const login = async (email: string, password: string): Promise<UserProfile> => {
    const cleanEmail = email.trim().toLowerCase();
    const isOffline = typeof navigator !== 'undefined' && !navigator.onLine;

    // 1. If offline, verify against local IndexedDB profiles or localStorage
    if (isOffline) {
      const localProfile = await offlineDb.getProfileByEmail(cleanEmail);
      if (localProfile && localProfile.status !== 'rejected') {
        const offlineUser: UserProfile = {
          id: localProfile.id,
          email: localProfile.email,
          full_name: localProfile.full_name || localProfile.name || cleanEmail.split('@')[0],
          role: localProfile.role,
          status: localProfile.status,
          company_id: localProfile.company_id || 'biz-main',
          branch_id: localProfile.branch_id || 'branch-1792458194300-3i4l',
          company_name: localProfile.businessName || 'BistroConta Pro',
          branch_name: localProfile.branch_name || 'Cafeteria Calle A',
        };
        setCurrentUser(offlineUser);
        if (typeof localStorage !== 'undefined') {
          localStorage.setItem('bistro_user', JSON.stringify(offlineUser));
          localStorage.setItem('bistro_tenant_id', offlineUser.company_id || 'biz-main');
        }
        return offlineUser;
      }
    }

    try {
      const { data, error } = await supabase.auth.signInWithPassword({
        email: cleanEmail,
        password,
      });

      if (error || !data.user) {
        // Fallback to local profile if network error occurred during password sign in
        if (error && (error.message.includes('fetch') || error.message.includes('network') || error.status === 0)) {
          const cachedProfile = await offlineDb.getProfileByEmail(cleanEmail);
          if (cachedProfile) {
            const offUser: UserProfile = {
              id: cachedProfile.id,
              email: cachedProfile.email,
              full_name: cachedProfile.full_name || cleanEmail.split('@')[0],
              role: cachedProfile.role,
              status: cachedProfile.status,
              company_id: cachedProfile.company_id || 'biz-main',
              branch_id: cachedProfile.branch_id || 'branch-1792458194300-3i4l',
              company_name: cachedProfile.businessName || 'BistroConta Pro',
              branch_name: cachedProfile.branch_name || 'Cafeteria Calle A',
            };
            setCurrentUser(offUser);
            return offUser;
          }
        }
        throw new Error(error?.message || 'Credenciales incorrectas. Verifique su correo y contraseña.');
      }

      const metaName = (data.user.user_metadata?.full_name || data.user.user_metadata?.name || '') as string;
      const full = await fetchFullProfile(data.user.id, data.user.email, metaName);
      const isOwner = cleanEmail === 'r.mesa0203@gmail.com';
      const finalProfile: UserProfile = full || {
        id: data.user.id,
        email: cleanEmail,
        full_name: metaName || cleanEmail.split('@')[0],
        role: isOwner ? 'admin' : 'pending',
        status: isOwner ? 'active' : 'pending_approval',
        company_id: 'biz-main',
        branch_id: isOwner ? 'branch-main' : null,
        company_name: 'BistroConta Pro',
        branch_name: isOwner ? 'Sede Principal' : 'Pendiente de asignación',
      };

      setCurrentUser(finalProfile);
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem('bistro_user', JSON.stringify(finalProfile));
        localStorage.setItem('bistro_tenant_id', finalProfile.company_id || 'biz-main');
      }

      // Persist in IndexedDB
      await offlineDb.saveProfile({
        id: finalProfile.id,
        email: finalProfile.email,
        full_name: finalProfile.full_name,
        name: finalProfile.full_name,
        role: finalProfile.role,
        roleTitle: finalProfile.role === 'admin' ? 'Administrador' : finalProfile.role === 'cajero' ? 'Cajero' : 'Personal',
        pin: '1234',
        company_id: finalProfile.company_id || 'biz-main',
        branch_id: finalProfile.branch_id,
        branch_name: finalProfile.branch_name,
        businessName: finalProfile.company_name,
        status: finalProfile.status,
        updated_at: new Date().toISOString(),
      });

      return finalProfile;
    } catch (err: any) {
      // If network failed during login, attempt local profile lookup
      const cached = await offlineDb.getProfileByEmail(cleanEmail);
      if (cached && (err.message?.includes('fetch') || err.message?.includes('network') || !navigator.onLine)) {
        const offUser: UserProfile = {
          id: cached.id,
          email: cached.email,
          full_name: cached.full_name || cleanEmail.split('@')[0],
          role: cached.role,
          status: cached.status,
          company_id: cached.company_id || 'biz-main',
          branch_id: cached.branch_id || 'branch-1792458194300-3i4l',
          company_name: cached.businessName || 'BistroConta Pro',
          branch_name: cached.branch_name || 'Cafeteria Calle A',
        };
        setCurrentUser(offUser);
        return offUser;
      }
      throw err;
    }
  };

  const logout = async (): Promise<void> => {
    try {
      await supabase.auth.signOut();
    } catch (err) {
      console.warn('[AuthContext] Error signing out:', err);
    } finally {
      setCurrentUser(null);
      if (typeof localStorage !== 'undefined') {
        localStorage.removeItem('bistro_user');
      }
    }
  };

  // Initial session recovery & onAuthStateChange subscription
  useEffect(() => {
    let isMounted = true;

    const initAuth = async () => {
      try {
        const { data: sessionData } = await supabase.auth.getSession();
        const user = sessionData?.session?.user;
        if (user && isMounted) {
          const metaName = (user.user_metadata?.full_name || user.user_metadata?.name || '') as string;
          const profile = await fetchFullProfile(user.id, user.email, metaName);
          if (profile && isMounted) {
            setCurrentUser(profile);
            if (typeof localStorage !== 'undefined') {
              localStorage.setItem('bistro_user', JSON.stringify(profile));
              if (profile.company_id) {
                localStorage.setItem('bistro_tenant_id', profile.company_id);
              }
            }
          }
        }
      } catch (err) {
        console.warn('[AuthContext] Error recuperando sesión inicial:', err);
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    initAuth();

    const { data: authListener } = supabase.auth.onAuthStateChange(async (event, session) => {
      if (session?.user && isMounted) {
        const metaName = (session.user.user_metadata?.full_name || session.user.user_metadata?.name || '') as string;
        const profile = await fetchFullProfile(session.user.id, session.user.email, metaName);
        if (profile && isMounted) {
          setCurrentUser(profile);
          if (typeof localStorage !== 'undefined') {
            localStorage.setItem('bistro_user', JSON.stringify(profile));
            if (profile.company_id) {
              localStorage.setItem('bistro_tenant_id', profile.company_id);
            }
          }
        }
      } else if (event === 'SIGNED_OUT' && isMounted) {
        setCurrentUser(null);
        if (typeof localStorage !== 'undefined') {
          localStorage.removeItem('bistro_user');
        }
      }
    });

    return () => {
      isMounted = false;
      authListener?.subscription?.unsubscribe();
    };
  }, [fetchFullProfile]);

  return (
    <AuthContext.Provider value={{ currentUser, loading, login, logout, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth debe ser utilizado dentro de un AuthProvider');
  }
  return context;
};
