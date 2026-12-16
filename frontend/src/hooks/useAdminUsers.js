import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../admin/adminApi.js";
import { VIEWER_ROLE } from "../utils/adminUsers.js";

// 사용자 목록 + 각 사용자의 realm 역할 (상태 변경 없음)
async function loadUsers() {
  const list = await adminApi.listUsers();
  return Promise.all(list.map(async (user) => ({
    ...user,
    roles: (await adminApi.getRealmRoles(user.id)).map((role) => role.name),
  })));
}

// 사용자 목록 조회와 승인·거절·회수·다시 허용. 화면은 이 hook만 사용합니다.
export default function useAdminUsers() {
  const [me, setMe] = useState(null);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const fetchUsers = useCallback(() => loadUsers().then(
    (list) => { setUsers(list); setError(""); setLoading(false); },
    (err) => { setError(err.message || String(err)); setLoading(false); },
  ), []);

  const reload = useCallback(() => {
    setLoading(true);
    return fetchUsers();
  }, [fetchUsers]);

  useEffect(() => {
    adminApi.whoami().then(setMe, () => setMe(null));
    fetchUsers();
  }, [fetchUsers]);

  const ACTIONS = {
    approve: (user) => adminApi.addRealmRole(user.id, VIEWER_ROLE),
    reject: async (user) => {
      await adminApi.removeRealmRole(user.id, VIEWER_ROLE);
      await adminApi.setEnabled(user.id, false);
    },
    revoke: (user) => adminApi.removeRealmRole(user.id, VIEWER_ROLE),
    enable: (user) => adminApi.setEnabled(user.id, true),
  };

  const run = async (action, user) => {
    setBusyId(user.id);
    try {
      await ACTIONS[action](user);
      await reload();
      return true;
    } catch (err) {
      setError(err.message || String(err));
      return false;
    } finally {
      setBusyId(null);
    }
  };

  return { me, users, loading, error, busyId, reload, run, source: adminApi.source };
}
