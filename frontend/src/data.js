import { useEffect, useState } from 'react';

const cache = new Map();

export function fetchJSON(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(`${import.meta.env.BASE_URL}data/${path}`).then((r) => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    }));
  }
  return cache.get(path);
}

export function useJSON(path) {
  const [state, setState] = useState({ data: null, error: null });
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setState({ data: null, error: null });
    fetchJSON(path).then(
      (data) => alive && setState({ data, error: null }),
      (error) => alive && setState({ data: null, error }),
    );
    return () => { alive = false; };
  }, [path]);
  return state;
}

/** Turn a column-oriented {cols, data} unit file into an array of row objects. */
export function rows(unitFile) {
  if (!unitFile) return [];
  const { data } = unitFile;
  const keys = Object.keys(data);
  const n = data[keys[0]].length;
  return Array.from({ length: n }, (_, i) => Object.fromEntries(keys.map((k) => [k, data[k][i]])));
}

export function fmt(v, d = 3) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  const a = Math.abs(v);
  if (a !== 0 && (a >= 1e5 || a < 1e-3)) return v.toExponential(2);
  return Number(v.toPrecision(d + 2)).toLocaleString(undefined, { maximumFractionDigits: d });
}

export const ROLE_LABEL = {
  operating_condition: 'Flight condition',
  measured: 'Physical sensor',
  virtual: 'Virtual sensor',
  health_parameter: 'Health parameter',
  auxiliary: 'Auxiliary',
  target: 'Target',
};
