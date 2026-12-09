import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';

const KEY = 'taskforge.project';
export const PRIMARY_PROJECT = 'workboard';

/** The application a page is showing: ?project=<id>, remembered across pages. */
export function useSelectedProject(): [string, (id: string) => void] {
  const [params, setParams] = useSearchParams();
  const current = params.get('project') || localStorage.getItem(KEY) || PRIMARY_PROJECT;
  const select = useCallback(
    (id: string) => {
      localStorage.setItem(KEY, id);
      setParams((p) => {
        const next = new URLSearchParams(p);
        next.set('project', id);
        return next;
      }, { replace: true });
    },
    [setParams],
  );
  return [current, select];
}

export function rememberProject(id: string) {
  localStorage.setItem(KEY, id);
}
