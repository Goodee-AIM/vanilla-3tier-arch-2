// 관리자 화면 사용자 목록 조회와 승인·거절·회수·재허용
import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../admin/adminApi.js";
import { PENDING_GROUP, PENDING_ROLE, approvedRoles, hasPendingRole, isInPendingGroup } from "../utils/adminUsers.js";

async function loadUsers() {
  const list = await adminApi.listUsers();
  return Promise.all(list.map(async (user) => {
    const [roles, groups] = await Promise.all([adminApi.getRealmRoles(user.id), adminApi.getUserGroups(user.id)]);
    return { ...user, roles: roles.map((role) => role.name), groups: groups.map((group) => group.name) };
  }));
}

const ACTIONS = {
  // 역할을 먼저 부여한 뒤 대기 역할·그룹 제거
  approve: async (user, role) => {
    await adminApi.addRealmRole(user.id, role);
    if (hasPendingRole(user)) await adminApi.removeRealmRole(user.id, PENDING_ROLE);
    if (isInPendingGroup(user)) await adminApi.removeFromGroup(user.id, PENDING_GROUP);
  },
  revoke: async (user) => {
    await adminApi.addRealmRole(user.id, PENDING_ROLE);
    await adminApi.addToGroup(user.id, PENDING_GROUP);
    for (const role of approvedRoles(user)) await adminApi.removeRealmRole(user.id, role);
  },
  reject: (user) => adminApi.setEnabled(user.id, false),
  enable: (user) => adminApi.setEnabled(user.id, true),
};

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

  const run = async (action, user, role) => {
    setBusyId(user.id);
    try {
      await ACTIONS[action](user, role);
      await reload();
      return true;
    } catch (err) {
      setError(err.message || String(err));
      return false;
    } finally {
      setBusyId(null);
    }
  };

  return { me, users, loading, error, busyId, reload, run };
}
