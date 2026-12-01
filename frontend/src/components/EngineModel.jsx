import { useMemo, useRef, useState } from 'react';
import { useFrame } from '@react-three/fiber';
import { Html } from '@react-three/drei';
import * as THREE from 'three';

const TYPE_COLOR = {
  compressor: '#338ced',
  turbine: '#9887ef',
  combustor: '#f2a600',
  duct: '#6b7280',
  nozzle: '#8b8b8b',
  casing: '#9ca3af',
  fairing: '#b0b0b0',
};
const CRITICAL = new THREE.Color('#dc3c3d');

/** Placement (x, r, theta[deg]) -> three.js position. Engine axis = +x. */
export function placementToVec(p) {
  const t = THREE.MathUtils.degToRad(p.theta ?? 0);
  return [p.x, p.r * Math.cos(t), p.r * Math.sin(t)];
}

function Frustum({ g, color, opacity, onClick, onOver, onOut, highlighted, solidHub = true }) {
  const len = g.x_end - g.x_start;
  const cx = (g.x_start + g.x_end) / 2;
  const hasHub = g.r_in_start > 0.01 || g.r_in_end > 0.01;
  return (
    <group position={[cx, 0, 0]} rotation={[0, 0, -Math.PI / 2]}>
      <mesh onClick={onClick} onPointerOver={onOver} onPointerOut={onOut} renderOrder={2}>
        <cylinderGeometry args={[g.r_out_end, g.r_out_start, len, 64, 1, true]} />
        <meshStandardMaterial color={color} transparent opacity={highlighted ? Math.min(1, opacity + 0.25) : opacity}
          side={THREE.DoubleSide} depthWrite={false} metalness={0.3} roughness={0.6}
          emissive={highlighted ? color : '#000'} emissiveIntensity={highlighted ? 0.35 : 0} />
      </mesh>
      {hasHub && (
        <mesh onClick={onClick} onPointerOver={onOver} onPointerOut={onOut}>
          <cylinderGeometry args={[g.r_in_end, g.r_in_start, len, 48, 1, !solidHub]} />
          {solidHub ? (
            <meshStandardMaterial color={color} metalness={0.5} roughness={0.45}
              emissive={highlighted ? color : '#000'} emissiveIntensity={highlighted ? 0.35 : 0} />
          ) : (
            <meshStandardMaterial color={color} transparent opacity={highlighted ? 0.3 : opacity}
              side={THREE.DoubleSide} depthWrite={false} />
          )}
        </mesh>
      )}
    </group>
  );
}

function Blades({ g, count, color, speedRef, spin = 1 }) {
  const ref = useRef();
  useFrame((_, dt) => {
    if (ref.current) ref.current.rotation.x += dt * spin * (speedRef.current ?? 0);
  });
  const rIn = Math.max(g.r_in_start, g.r_in_end);
  const rOut = Math.min(g.r_out_start, g.r_out_end) * 0.98;
  const span = rOut - rIn;
  const chord = (g.x_end - g.x_start) * 0.7;
  return (
    <group ref={ref} position={[(g.x_start + g.x_end) / 2, 0, 0]}>
      {Array.from({ length: count }, (_, i) => {
        const a = (i / count) * Math.PI * 2;
        return (
          <group key={i} rotation={[a, 0, 0]}>
            <mesh position={[0, rIn + span / 2, 0]} rotation={[0, 0.6, 0]}>
              <boxGeometry args={[chord, span, 0.012]} />
              <meshStandardMaterial color={color} metalness={0.7} roughness={0.3} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

function StageDisks({ g, stages, color, speedRef }) {
  const ref = useRef();
  useFrame((_, dt) => { if (ref.current) ref.current.rotation.x += dt * (speedRef.current ?? 0); });
  const len = g.x_end - g.x_start;
  return (
    <group ref={ref}>
      {Array.from({ length: stages }, (_, i) => {
        const f = (i + 0.5) / stages;
        const x = g.x_start + f * len;
        const rIn = g.r_in_start + f * (g.r_in_end - g.r_in_start);
        const rOut = g.r_out_start + f * (g.r_out_end - g.r_out_start);
        return (
          <mesh key={i} position={[x, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
            <ringGeometry args={[rIn, rOut * 0.97, 48, 1]} />
            <meshStandardMaterial color={color} side={THREE.DoubleSide} transparent opacity={0.55} wireframe={i % 2 === 1} />
          </mesh>
        );
      })}
    </group>
  );
}

export default function EngineModel({
  mdl, values, ranges, componentSeverity, selected, onSelect, showLabels, showVirtual, showStations, speeds,
  showSensors = true, neutral = false,
}) {
  const [hover, setHover] = useState(null);
  const lpSpeed = useRef(0);
  const hpSpeed = useRef(0);
  // rotate visually at a scaled-down rate proportional to physical speed
  lpSpeed.current = (speeds?.Nf ?? 0) / 2000;
  hpSpeed.current = (speeds?.Nc ?? 0) / 4000;

  const sensors = useMemo(
    () => (showSensors ? mdl.signals.filter((s) => s.placement && (showVirtual || s.role !== 'virtual')) : []),
    [mdl, showVirtual, showSensors],
  );

  const colorFor = (c) => {
    const base = new THREE.Color(neutral ? '#8a8f98' : (TYPE_COLOR[c.type] ?? '#888'));
    const sev = componentSeverity?.[c.id] ?? 0;
    return '#' + base.clone().lerp(CRITICAL, sev).getHexString();
  };

  const sensorColor = (s) => {
    const v = values?.[s.symbol];
    const rg = ranges?.[s.symbol];
    if (v === undefined || !rg) return '#9c9c9c';
    const t = Math.max(0, Math.min(1, (v - rg[0]) / (rg[1] - rg[0] || 1)));
    // sequential: blue (low) -> amber (high), single perceptual ramp
    return '#' + new THREE.Color('#1757ac').lerp(new THREE.Color('#fbb315'), t).getHexString();
  };

  return (
    <group>
      {/* Shafts */}
      {mdl.shafts.map((s) => (
        <mesh key={s.id} position={[(s.geometry.x_start + s.geometry.x_end) / 2, 0, 0]} rotation={[0, 0, -Math.PI / 2]}
          onClick={(e) => { e.stopPropagation(); onSelect({ kind: 'shaft', id: s.id }); }}>
          <cylinderGeometry args={[s.geometry.radius, s.geometry.radius, s.geometry.x_end - s.geometry.x_start, 24]} />
          <meshStandardMaterial color={s.id === 'lp_shaft' ? '#7aa2d6' : '#d6a37a'} metalness={0.8} roughness={0.3}
            emissive={selected?.id === s.id ? '#ffffff' : '#000'} emissiveIntensity={selected?.id === s.id ? 0.25 : 0} />
        </mesh>
      ))}

      {/* Components */}
      {mdl.components.map((c, ci) => {
        const isShell = ['casing', 'duct'].includes(c.type) || c.id === 'inlet';
        const color = colorFor(c);
        const handlers = {
          onClick: (e) => { e.stopPropagation(); onSelect({ kind: 'component', id: c.id }); },
          onOver: (e) => { e.stopPropagation(); setHover(c.id); document.body.style.cursor = 'pointer'; },
          onOut: () => { setHover(null); document.body.style.cursor = 'auto'; },
        };
        const g = c.geometry;
        return (
          <group key={c.id}>
            <Frustum g={c.id === 'inlet' ? { ...g, r_in_start: 0, r_in_end: 0 } : g} color={color}
              opacity={isShell ? 0.06 : 0.3} solidHub={!isShell} highlighted={hover === c.id || selected?.id === c.id} {...handlers} />
            {c.id === 'fan' && <Blades g={g} count={g.blades ?? 22} color={color} speedRef={lpSpeed} />}
            {['lpc', 'hpc', 'hpt', 'lpt'].includes(c.id) && (
              <StageDisks g={g} stages={g.stages ?? 3} color={color} speedRef={c.spool === 'hp_shaft' ? hpSpeed : lpSpeed} />
            )}
            {showLabels && !['nacelle', 'core_cowl', 'spinner', 'inlet'].includes(c.id) && (
              <Html position={[(g.x_start + g.x_end) / 2, -(Math.max(g.r_out_start, g.r_out_end) + (ci % 2 ? 0.12 : 0.42)), 0]} center zIndexRange={[10, 0]}>
                <div className="comp-label">{c.name}</div>
              </Html>
            )}
          </group>
        );
      })}

      {/* Stations */}
      {showStations && mdl.stations.map((st) => (
        <group key={st.id} position={[st.x, 0, 0]}>
          <mesh rotation={[0, Math.PI / 2, 0]}>
            <ringGeometry args={[st.r - 0.005, st.r + 0.005, 64]} />
            <meshBasicMaterial color="#efefef" transparent opacity={0.35} side={THREE.DoubleSide} />
          </mesh>
          {showLabels && (
            <Html position={[0, -st.r - 0.02, 0]} center zIndexRange={[10, 0]}>
              <div className="comp-label" style={{ color: '#efefef', opacity: 0.7 }}>St {st.id}</div>
            </Html>
          )}
        </group>
      ))}

      {/* Sensors */}
      {sensors.map((s) => {
        const pos = placementToVec(s.placement);
        const virt = s.role === 'virtual';
        const isSel = selected?.id === s.symbol;
        const isHover = hover === s.symbol;
        return (
          <group key={s.symbol} position={pos}>
            <mesh
              onClick={(e) => { e.stopPropagation(); onSelect({ kind: 'sensor', id: s.symbol }); }}
              onPointerOver={(e) => { e.stopPropagation(); setHover(s.symbol); document.body.style.cursor = 'pointer'; }}
              onPointerOut={() => { setHover(null); document.body.style.cursor = 'auto'; }}>
              {virt ? <octahedronGeometry args={[0.035]} /> : <sphereGeometry args={[0.045, 20, 20]} />}
              <meshStandardMaterial color={sensorColor(s)} wireframe={virt}
                emissive={sensorColor(s)} emissiveIntensity={isSel || isHover ? 0.9 : 0.35} />
            </mesh>
            {(isSel || isHover) && (
              <mesh>
                <sphereGeometry args={[0.075, 20, 20]} />
                <meshBasicMaterial color="#efefef" wireframe transparent opacity={0.5} />
              </mesh>
            )}
            {(showLabels || isSel || isHover) && (
              <Html position={[0.05, 0, 0]} zIndexRange={[20, 10]}>
                <div className={`sensor-label ${virt ? 'virtual' : ''}`}>{s.symbol}</div>
              </Html>
            )}
          </group>
        );
      })}
    </group>
  );
}
