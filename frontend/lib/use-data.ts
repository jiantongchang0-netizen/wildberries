"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export function useData<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setLoading(true); setError("");
    try { setData(await api<T>(path)); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "未知错误"); }
    finally { setLoading(false); }
  }, [path]);
  useEffect(() => { void reload(); }, [reload]);
  return { data, loading, error, reload };
}

