import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../admin/adminApi.js";
import { PENDING_GROUP, PENDING_ROLE, approvedRoles, hasPendingRole, isInPendingGroup } from "../utils/adminUsers.js";

// 사용자 목록 + 각 사용자의 realm 역할·그룹 (상태 변경 없음)
async function loadUsers() {
  const list = await adminApi.listUsers();
  return Promise.all(list.map(async (user) => {
    const [roles, groups] = await Promise.all([adminApi.getRealmRoles(user.id), adminApi.getUserGroups(user.id)]);
    return { ...user, roles: roles.map((role) => role.name), groups: groups.map((group) => group.name) };
  }));
}

// 작업 정의
// - approve: pending-members 그룹·aim-pending 역할 제거 + 관리자가 고른 역할 부여
//            (역할을 먼저 붙이고 대기 표시를 지운다: 중간에 실패해도 "역할 없음" 상태가 생기지 않게)
// - revoke : 승인 역할 제거 + aim-pending 역할·pending-members 그룹 다시 부여 (승인 대기로)
// - reject : 로그인 차단만 (역할·그룹은 그대로 → 다시 허용하면 이전 상태로)
// - enable : 로그인 다시 허용
const ACTIONS = {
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

  return { me, users, loading, error, busyId, reload, run, source: adminApi.source };
}
