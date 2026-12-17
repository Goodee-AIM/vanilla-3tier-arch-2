// 관리자 화면: 승인 대기 목록 조회, 승인·거절
import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../admin/adminApi.js";

const ACTIONS = {
  approve: (user, role) => adminApi.approve(user.id, role),
  reject: (user) => adminApi.reject(user.id),
};

export default function useAdminUsers() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const fetchUsers = useCallback(() => adminApi.listPending().then(
    (list) => { setUsers(list); setError(""); setLoading(false); },
    (err) => { setError(err.message || String(err)); setLoading(false); },
  ), []);

  const reload = useCallback(() => {
    setLoading(true);
    return fetchUsers();
  }, [fetchUsers]);

  useEffect(() => {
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

  return { users, loading, error, busyId, reload, run };
}
