import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

// Page tab kept in the URL (?tab=...) so sidebar links can open a specific tab.
export function useTabParam(defaultTab, key = "tab") {
  const [params, setParams] = useSearchParams();
  const tab = params.get(key) || defaultTab;
  const setTab = useCallback((value) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set(key, value);
      return next;
    }, { replace: true });
  }, [setParams, key]);
  return [tab, setTab];
}
