import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export interface Heart3DCanvasProps {
  pixelSize: number;
  mode?: 'idle' | 'loop' | 'repeat-2';
  showOrbitals?: boolean;
  showStethoscope?: boolean;
  onCycleComplete?: () => void;
  className?: string;
}

// Module-level geometry cache so identical detail levels compute once in ~5ms
const heartGeometryCache = new Map<number, THREE.BufferGeometry>();

/**
 * Evaluates Taubin's classic smooth implicit 3D heart surface:
 *   F(x, y, z) = (x^2 + 9/4 z^2 + y^2 - 1)^3 - x^2 y^3 - 9/80 z^2 y^3 = 0
 * Verified star-shaped around the origin (exact 1 root along every ray).
 */
function evalTaubinHeart(x: number, y: number, z: number): number {
  const y2 = y * y;
  const y3 = y2 * y;
  const x2 = x * x;
  const z2 = z * z;
  const a = x2 + 2.25 * z2 + y2 - 1.0;
  return a * a * a - x2 * y3 - 0.1125 * z2 * y3;
}

function getSculptedHeartGeometry(detail: number): THREE.BufferGeometry {
  const cached = heartGeometryCache.get(detail);
  if (cached) return cached;

  const rawGeo = new THREE.IcosahedronGeometry(1, detail);
  // Delete attributes before welding vertices so all shared vertices merge cleanly
  rawGeo.deleteAttribute('normal');
  rawGeo.deleteAttribute('uv');
  const geo = mergeVertices(rawGeo, 1e-4);
  rawGeo.dispose();

  const pos = geo.getAttribute('position') as THREE.BufferAttribute;
  const count = pos.count;
  const colors = new Float32Array(count * 3);

  const cDeepGarnet = new THREE.Color('#610314');
  const cCardinal = new THREE.Color('#C8102E');
  const cRubyHighlight = new THREE.Color('#F2294B');
  const cApexRuby = new THREE.Color('#96071F');
  const tmpColor = new THREE.Color();

  for (let i = 0; i < count; i++) {
    const vx = pos.getX(i);
    const vy = pos.getY(i);
    const vz = pos.getZ(i);
    const len = Math.hypot(vx, vy, vz) || 1;
    const dx = vx / len;
    const dy = vy / len;
    const dz = vz / len;

    // 36-step bisection yields ~1e-10 radial precision
    let lo = 0.04;
    let hi = 1.95;
    for (let s = 0; s < 36; s++) {
      const mid = 0.5 * (lo + hi);
      if (evalTaubinHeart(mid * dx, mid * dy, mid * dz) < 0) {
        lo = mid;
      } else {
        hi = mid;
      }
    }
    const r = 0.5 * (lo + hi);

    // Refined sculptural proportions & centered geometric pivot
    const px = r * dx * 1.0;
    const py = (r * dy - 0.13) * 1.04;
    const pz = r * dz * 1.04;

    pos.setXYZ(i, px, py, pz);

    // Sculpted vertex ruby color shading for jewel-like subsurface depth
    tmpColor.copy(cCardinal);

    // Upper lobes glow warmly toward scarlet
    const lobeFactor = THREE.MathUtils.clamp((py + 0.15) / 1.1, 0, 1);
    tmpColor.lerp(cRubyHighlight, lobeFactor * 0.42);

    // Lower apex tapers into deeper velvet garnet
    const apexFactor = THREE.MathUtils.clamp((-py - 0.2) / 0.95, 0, 1);
    tmpColor.lerp(cApexRuby, apexFactor * 0.55);

    // Deepen the top central cleft valley for rich ambient occlusion
    const cleftProximity =
      Math.exp(-(px * px) / 0.09) *
      Math.exp(-(pz * pz) / 0.18) *
      THREE.MathUtils.clamp((py - 0.45) / 0.55, 0, 1);
    tmpColor.lerp(cDeepGarnet, cleftProximity * 0.72);

    colors[i * 3] = tmpColor.r;
    colors[i * 3 + 1] = tmpColor.g;
    colors[i * 3 + 2] = tmpColor.b;
  }

  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  geo.computeBoundingSphere();

  heartGeometryCache.set(detail, geo);
  return geo;
}

/**
 * Physiological slow Lub-Dub (S1 + S2) heartbeat envelope in [0, 1].
 * Phase tau in [0, 1) completes one calm, dignified cardiac cycle.
 */
function cardiacBeatEnvelope(tau: number): number {
  const s1 = Math.exp(-Math.pow((tau - 0.14) / 0.046, 2));
  const s2 = 0.56 * Math.exp(-Math.pow((tau - 0.31) / 0.042, 2));
  return Math.min(1, s1 + s2);
}

/**
 * Builds an offline luxury studio lighting environment map so the ruby heart
 * catches crisp Cartier/Apple-style softbox highlights with zero external assets.
 */
function buildStudioEnvironment(renderer: THREE.WebGLRenderer): THREE.WebGLRenderTarget {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();

  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color('#220309');

  const panelGeo = new THREE.PlaneGeometry(1, 1);

  // Main upper-left vertical softbox (creates signature crisp specular ribbon)
  const keyMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(5.5, 4.9, 5.0), side: THREE.DoubleSide });
  const keyPanel = new THREE.Mesh(panelGeo, keyMat);
  keyPanel.position.set(-4.2, 3.8, 4.4);
  keyPanel.scale.set(3.2, 6.2, 1);
  keyPanel.lookAt(0, 0, 0);
  envScene.add(keyPanel);

  // Upper-right warm rose-champagne kicker
  const rightMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(4.2, 2.8, 3.1), side: THREE.DoubleSide });
  const rightPanel = new THREE.Mesh(panelGeo, rightMat);
  rightPanel.position.set(5.2, 2.2, 3.0);
  rightPanel.scale.set(2.8, 4.6, 1);
  rightPanel.lookAt(0, 0, 0);
  envScene.add(rightPanel);

  // Cool crisp rim panel behind-left for razor edge separation
  const rimMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.6, 3.1, 4.0), side: THREE.DoubleSide });
  const rimPanel = new THREE.Mesh(panelGeo, rimMat);
  rimPanel.position.set(-3.6, 2.8, -5.0);
  rimPanel.scale.set(4.5, 4.0, 1);
  rimPanel.lookAt(0, 0, 0);
  envScene.add(rimPanel);

  // Subtle top studio strip for crisp metallic binaural & diaphragm speculars
  const topMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(4.4, 4.3, 4.6), side: THREE.DoubleSide });
  const topPanel = new THREE.Mesh(panelGeo, topMat);
  topPanel.position.set(0.4, 6.0, 1.5);
  topPanel.scale.set(5.4, 2.8, 1);
  topPanel.lookAt(0, 0, 0);
  envScene.add(topPanel);

  // Cool titanium front-left fill strip so brushed steel gleams cleanly
  const steelStripMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(3.4, 3.8, 4.4), side: THREE.DoubleSide });
  const steelStrip = new THREE.Mesh(panelGeo, steelStripMat);
  steelStrip.position.set(-4.6, 0.8, 4.2);
  steelStrip.scale.set(2.2, 5.2, 1);
  steelStrip.lookAt(0, 0, 0);
  envScene.add(steelStrip);

  // Warm ruby floor bounce
  const floorMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.4, 0.22, 0.35), side: THREE.DoubleSide });
  const floorPanel = new THREE.Mesh(panelGeo, floorMat);
  floorPanel.position.set(0, -5.5, 1.0);
  floorPanel.scale.set(8.0, 8.0, 1);
  floorPanel.lookAt(0, 0, 0);
  envScene.add(floorPanel);

  const envRT = pmrem.fromScene(envScene, 0.03);

  panelGeo.dispose();
  keyMat.dispose();
  rightMat.dispose();
  rimMat.dispose();
  topMat.dispose();
  steelStripMat.dispose();
  floorMat.dispose();
  pmrem.dispose();

  return envRT;
}

/**
 * Fallback crisp 3D-shaded SVG heart + articulated stethoscope when WebGL is unavailable or reduced motion is preferred.
 */
const FallbackHeartSVG: React.FC<{ size: number; animate: boolean; showStethoscope?: boolean }> = ({
  size,
  animate,
  showStethoscope = true,
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 120 120"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={animate ? 'animate-heart-lubdub' : ''}
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="cl-heart-ruby" cx="38%" cy="30%" r="72%">
        <stop offset="0%" stopColor="#FF5F7D" />
        <stop offset="30%" stopColor="#D81234" />
        <stop offset="72%" stopColor="#9E0822" />
        <stop offset="100%" stopColor="#5D0212" />
      </radialGradient>
      <linearGradient id="cl-heart-gloss" x1="18%" y1="12%" x2="58%" y2="62%">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.68" />
        <stop offset="45%" stopColor="#FFD2DA" stopOpacity="0.16" />
        <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
      </linearGradient>
      <linearGradient id="cl-steel" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#FFFFFF" />
        <stop offset="48%" stopColor="#CBD5E1" />
        <stop offset="100%" stopColor="#475569" />
      </linearGradient>
      <linearGradient id="cl-gold" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#FDE68A" />
        <stop offset="55%" stopColor="#D4AF37" />
        <stop offset="100%" stopColor="#854D0E" />
      </linearGradient>
      <linearGradient id="cl-tube" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#334155" />
        <stop offset="50%" stopColor="#1E293B" />
        <stop offset="100%" stopColor="#0F172A" />
      </linearGradient>
    </defs>
    {/* Sculpted cardinal heart body (shifted slightly right/down for clean binaural negative space) */}
    <path
      d="M65 95C62.8 95 60.7 94.2 58.9 92.6C40.8 76.5 28.6 65.1 28.6 48.8C28.6 36.5 38.1 26.8 50.3 26.8C57.1 26.8 61.9 30.2 65 34.8C68.1 30.2 72.9 26.8 79.7 26.8C91.9 26.8 101.4 36.5 101.4 48.8C101.4 65.1 89.2 76.5 71.1 92.6C69.3 94.2 67.2 95 65 95Z"
      fill="url(#cl-heart-ruby)"
    />
    <path
      d="M50.3 30.1C40.2 30.1 32.3 38 32.3 48.6C32.3 55.4 35.4 62.3 42 69.8C39 59.3 42 43.5 54.1 36.6C57.3 34.7 60 32.9 61.3 31.6C58.4 30.6 54.7 30.1 50.3 30.1Z"
      fill="url(#cl-heart-gloss)"
    />
    {showStethoscope && (
      <g>
        {/* Symmetrical binaural headset arms & spring arch floating cleanly in upper-left margin */}
        <path
          d="M23.5 16.5C15.5 20.5 12.8 30.8 17.4 42.2L21.5 50.5"
          stroke="url(#cl-steel)"
          strokeWidth="2.8"
          strokeLinecap="round"
        />
        <path
          d="M37.8 20.5C39.6 29.2 35.8 37.8 29.2 44.8L21.5 50.5"
          stroke="url(#cl-steel)"
          strokeWidth="2.8"
          strokeLinecap="round"
        />
        <path
          d="M17.2 35.8C21.8 40.6 28.4 40.2 33.4 35.8"
          stroke="#64748B"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        {/* Olive ear tips */}
        <ellipse cx="24.2" cy="16.2" rx="3.1" ry="2.1" transform="rotate(-14 24.2 16.2)" fill="#1E293B" />
        <ellipse cx="37.2" cy="19.8" rx="3.1" ry="2.1" transform="rotate(16 37.2 19.8)" fill="#1E293B" />
        {/* Smooth continuous acoustic tubing sweeping cleanly around heart apex */}
        <path
          d="M21.5 50.5C14.8 68.5 22.8 95.5 49.5 103.8C70.2 110 90.2 98.5 94.2 79.5"
          stroke="url(#cl-tube)"
          strokeWidth="5.0"
          strokeLinecap="round"
        />
        <path
          d="M21.5 50.5C14.8 68.5 22.8 95.5 49.5 103.8C70.2 110 90.2 98.5 94.2 79.5"
          stroke="#64748B"
          strokeOpacity="0.48"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
        {/* Brushed steel Y-yoke & champagne gold ferrule */}
        <rect x="17.2" y="47.2" width="7.8" height="8.5" rx="3.2" transform="rotate(-18 17.2 47.2)" fill="url(#cl-steel)" />
        <rect x="18.0" y="53.1" width="6.8" height="2.4" rx="1.1" transform="rotate(-18 18.0 53.1)" fill="url(#cl-gold)" />
        {/* Dual-head stainless steel & ruby-core chestpiece */}
        <circle cx="94" cy="75.5" r="9.6" fill="url(#cl-steel)" stroke="#334155" strokeWidth="1.1" />
        <circle cx="94" cy="75.5" r="7.4" fill="none" stroke="url(#cl-gold)" strokeWidth="1.4" />
        <circle cx="94" cy="75.5" r="6.0" fill="#E2E8F0" stroke="#64748B" strokeWidth="0.6" />
        <circle cx="94" cy="75.5" r="2.9" fill="#C8102E" />
      </g>
    )}
  </svg>
);

export const Heart3DCanvas: React.FC<Heart3DCanvasProps> = ({
  pixelSize,
  mode = 'idle',
  showOrbitals = false,
  showStethoscope = true,
  onCycleComplete,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const pointerTargetRef = useRef<{ x: number; y: number; hovered: boolean }>({
    x: 0,
    y: 0,
    hovered: false,
  });
  const onCycleCompleteRef = useRef(onCycleComplete);
  onCycleCompleteRef.current = onCycleComplete;
  const modeRef = useRef(mode);
  modeRef.current = mode;
  const isRepeat2 = mode === 'repeat-2';

  const [useFallback, setUseFallback] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (prefersReducedMotion) {
      setUseFallback(true);
      if (mode === 'repeat-2' && onCycleCompleteRef.current) {
        const t = window.setTimeout(() => onCycleCompleteRef.current?.(), 1400);
        return () => window.clearTimeout(t);
      }
      return;
    }

    let renderer: THREE.WebGLRenderer | null = null;
    let envRT: THREE.WebGLRenderTarget | null = null;
    let animId = 0;
    let disposed = false;

    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
    } catch {
      setUseFallback(true);
      if (mode === 'repeat-2' && onCycleCompleteRef.current) {
        const t = window.setTimeout(() => onCycleCompleteRef.current?.(), 2400);
        return () => window.clearTimeout(t);
      }
      return;
    }

    const canvas = renderer.domElement;
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    canvas.style.display = 'block';
    canvas.setAttribute('aria-hidden', 'true');

    const handleContextLost = (e: Event) => {
      e.preventDefault();
      setUseFallback(true);
    };
    canvas.addEventListener('webglcontextlost', handleContextLost);

    let scene: THREE.Scene;
    let camera: THREE.PerspectiveCamera;
    let heartMat: THREE.MeshPhysicalMaterial;
    let heartMesh: THREE.Mesh;
    let emblemGroup: THREE.Group;
    let heartGroup: THREE.Group;
    let scopeGroup: THREE.Group | null = null;
    let chestPieceGroup: THREE.Group | null = null;
    const chestRestPos = new THREE.Vector3(0.70, -0.34, 0.72);
    const chestOutDir = new THREE.Vector3(0.42, 0.06, 0.905).normalize();
    let diaphragmMat: THREE.MeshPhysicalMaterial | null = null;
    let acousticRingMesh: THREE.Mesh | null = null;
    let acousticRingMat: THREE.MeshBasicMaterial | null = null;
    const disposableGeos: THREE.BufferGeometry[] = [];
    const disposableMats: THREE.Material[] = [];
    let keyLight: THREE.DirectionalLight;
    let heartGlowLight: THREE.PointLight;
    const ringItems: {
      mesh: THREE.Mesh;
      geo: THREE.BufferGeometry;
      mat: THREE.MeshPhysicalMaterial;
      baseScale: number;
      tiltX: number;
      tiltZ: number;
      speed: number;
    }[] = [];

    try {
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
      renderer.setSize(pixelSize, pixelSize, false);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.24;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.setClearColor(0x000000, 0);

      container.innerHTML = '';
      container.appendChild(canvas);

      scene = new THREE.Scene();
      const usePMREM = pixelSize > 64;
      if (usePMREM) {
        envRT = buildStudioEnvironment(renderer);
        scene.environment = envRT.texture;
      } else {
        // Skip synchronous PMREM cubemap compilation on compact navbar/sidebar emblems
        scene.add(new THREE.HemisphereLight('#FFF0F3', '#480814', 1.45));
      }

      camera = new THREE.PerspectiveCamera(34, 1, 0.1, 50);
      const camZ = showOrbitals ? 6.15 : showStethoscope ? 5.75 : 5.05;
      camera.position.set(0, -0.02, camZ);

      // Adapt geometry density smoothly to icon footprint to reduce WebGL vertex latency
      const detail = pixelSize >= 120 ? 5 : 3;
      const heartGeo = getSculptedHeartGeometry(detail);

      heartMat = new THREE.MeshPhysicalMaterial({
        // Keep base color white so sculpted ruby vertexColors aren't doubly darkened
        color: new THREE.Color('#FFFFFF'),
        vertexColors: true,
        roughness: 0.13,
        metalness: 0.08,
        clearcoat: 1.0,
        clearcoatRoughness: 0.04,
        sheen: 0.85,
        sheenRoughness: 0.2,
        sheenColor: new THREE.Color('#FF6484'),
        ior: 1.54,
        reflectivity: 0.96,
        emissive: new THREE.Color('#5E0414'),
        emissiveIntensity: 0.16,
        envMapIntensity: 1.45,
      });

      // Unified emblem root guarantees heart & stethoscope move as one precision instrument
      emblemGroup = new THREE.Group();
      scene.add(emblemGroup);

      heartGroup = new THREE.Group();
      heartGroup.position.set(showStethoscope ? 0.12 : 0.0, 0.03, 0.0);
      heartGroup.scale.setScalar(showStethoscope ? 0.83 : 0.98);
      heartMesh = new THREE.Mesh(heartGeo, heartMat);
      heartGroup.add(heartMesh);
      emblemGroup.add(heartGroup);

      // Bespoke Littmann-grade Articulated 3D Stethoscope Cradling the Beating Heart
      if (showStethoscope) {
        scopeGroup = new THREE.Group();
        const segScale = pixelSize >= 120 ? 64 : 28;

        const steelMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#E8EEF5'),
          metalness: 0.94,
          roughness: 0.14,
          clearcoat: 0.92,
          clearcoatRoughness: 0.06,
          envMapIntensity: 1.75,
        });
        const goldAccentMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#DFBA4C'),
          metalness: 0.92,
          roughness: 0.16,
          clearcoat: 0.85,
          envMapIntensity: 1.55,
        });
        const tubeMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#232836'),
          metalness: 0.16,
          roughness: 0.28,
          clearcoat: 0.78,
          clearcoatRoughness: 0.14,
          sheen: 0.55,
          sheenColor: new THREE.Color('#94A3B8'),
        });
        const tipMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#1E2430'),
          roughness: 0.24,
          metalness: 0.06,
          clearcoat: 0.88,
        });
        diaphragmMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#CBD5E1'),
          emissive: new THREE.Color('#334155'),
          emissiveIntensity: 0.10,
          metalness: 0.25,
          roughness: 0.16,
          clearcoat: 0.95,
          clearcoatRoughness: 0.08,
          ior: 1.48,
        });
        disposableMats.push(steelMat, goldAccentMat, tubeMat, tipMat, diaphragmMat);

        // Sleek sculpted chestpiece positioned cleanly in front-right auscultation pocket
        chestPieceGroup = new THREE.Group();
        chestPieceGroup.position.copy(chestRestPos);
        const targetLook = chestRestPos.clone().add(chestOutDir);
        chestPieceGroup.lookAt(targetLook);

        // Lathe surgical-steel waisted dual-head chestpiece body (compact iconic 1:4 scale)
        const chestLathePts = [
          new THREE.Vector2(0.0, -0.075),
          new THREE.Vector2(0.115, -0.075),
          new THREE.Vector2(0.145, -0.05),
          new THREE.Vector2(0.138, -0.016),
          new THREE.Vector2(0.192, 0.004),
          new THREE.Vector2(0.215, 0.022),
          new THREE.Vector2(0.215, 0.050),
          new THREE.Vector2(0.196, 0.058),
          new THREE.Vector2(0.178, 0.044),
          new THREE.Vector2(0.0, 0.044),
        ];
        const drumGeo = new THREE.LatheGeometry(chestLathePts, 36);
        drumGeo.rotateX(Math.PI / 2);

        const bezelRingGeo = new THREE.TorusGeometry(0.201, 0.016, 16, 42);
        const innerTrackGeo = new THREE.TorusGeometry(0.112, 0.007, 12, 36);
        const memGeo = new THREE.CylinderGeometry(0.184, 0.184, 0.012, 36);
        memGeo.rotateX(Math.PI / 2);
        const jewelCoreGeo = new THREE.SphereGeometry(0.062, 24, 16);
        jewelCoreGeo.scale(1, 1, 0.45);
        const ringPulseGeo = new THREE.TorusGeometry(0.228, 0.011, 12, 42);

        // Rotatable angled stem exiting chestpiece cleanly along bottom-left tubing tangent
        const stemDir = new THREE.Vector3(-0.28, -0.88, -0.38).normalize();
        const stemWorldStart = chestRestPos.clone().add(stemDir.clone().multiplyScalar(0.16));
        const stemCenter = chestRestPos.clone().add(stemDir.clone().multiplyScalar(0.092));

        const stemProfilePts = [
          new THREE.Vector2(0.0, 0.0),
          new THREE.Vector2(0.054, 0.0),
          new THREE.Vector2(0.046, 0.06),
          new THREE.Vector2(0.040, 0.115),
          new THREE.Vector2(0.058, 0.14),
          new THREE.Vector2(0.048, 0.185),
          new THREE.Vector2(0.0, 0.185),
        ];
        const stemGeo = new THREE.LatheGeometry(stemProfilePts, 20);
        stemGeo.translate(0, -0.092, 0);
        const stemMesh = new THREE.Mesh(stemGeo, steelMat);
        stemMesh.position.copy(stemCenter);
        stemMesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), stemDir);

        const stemCollarGeo = new THREE.CylinderGeometry(0.058, 0.058, 0.026, 20);
        const stemCollarMesh = new THREE.Mesh(stemCollarGeo, goldAccentMat);
        stemCollarMesh.position.copy(chestRestPos.clone().add(stemDir.clone().multiplyScalar(0.14)));
        stemCollarMesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), stemDir);

        disposableGeos.push(drumGeo, bezelRingGeo, innerTrackGeo, memGeo, jewelCoreGeo, ringPulseGeo, stemGeo, stemCollarGeo);

        const drumMesh = new THREE.Mesh(drumGeo, steelMat);
        const bezelMesh = new THREE.Mesh(bezelRingGeo, goldAccentMat);
        bezelMesh.position.z = 0.050;
        const memMesh = new THREE.Mesh(memGeo, diaphragmMat);
        memMesh.position.z = 0.047;
        const innerTrackMesh = new THREE.Mesh(innerTrackGeo, steelMat);
        innerTrackMesh.position.z = 0.055;

        const jewelCoreMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#B80D2B'),
          emissive: new THREE.Color('#DC143C'),
          emissiveIntensity: 0.42,
          roughness: 0.14,
          metalness: 0.15,
          clearcoat: 1.0,
        });
        disposableMats.push(jewelCoreMat);
        const jewelCoreMesh = new THREE.Mesh(jewelCoreGeo, jewelCoreMat);
        jewelCoreMesh.position.z = 0.054;

        acousticRingMat = new THREE.MeshBasicMaterial({
          color: new THREE.Color('#FF4D6D'),
          transparent: true,
          opacity: 0.5,
        });
        disposableMats.push(acousticRingMat);
        acousticRingMesh = new THREE.Mesh(ringPulseGeo, acousticRingMat);
        acousticRingMesh.position.z = 0.064;

        chestPieceGroup.add(drumMesh, bezelMesh, memMesh, innerTrackMesh, jewelCoreMesh, acousticRingMesh);
        scopeGroup.add(chestPieceGroup, stemMesh, stemCollarMesh);

        // Anchor Y-yoke & anatomical twin binaural headset cleanly outside upper-left cardiac shoulder
        const yokeAnchor = new THREE.Vector3(-1.12, 0.16, 0.30);
        const tubeStart = new THREE.Vector3(-1.14, 0.08, 0.31);

        // Continuous acoustic cable seamlessly linking Y-yoke ferrule into chestpiece stem
        const mainTubeCurve = new THREE.CatmullRomCurve3([
          yokeAnchor.clone(),
          tubeStart,
          new THREE.Vector3(-1.18, -0.38, 0.33),
          new THREE.Vector3(-0.88, -0.96, 0.39),
          new THREE.Vector3(-0.08, -1.24, 0.45),
          new THREE.Vector3(0.55, -0.94, 0.54),
          new THREE.Vector3(0.65, -0.56, 0.62),
          stemWorldStart,
        ]);
        const mainTubeGeo = new THREE.TubeGeometry(mainTubeCurve, segScale, 0.048, 16, false);
        disposableGeos.push(mainTubeGeo);
        scopeGroup.add(new THREE.Mesh(mainTubeGeo, tubeMat));

        // Precision Y-yoke + Symmetrical Lyre Binaural Assembly facing broadside in clean upper-left margin
        const headsetGroup = new THREE.Group();
        headsetGroup.position.copy(yokeAnchor);
        headsetGroup.rotation.set(0.06, -0.18, 0.36);

        // Lathed Y-yoke stainless body & champagne-gold retention ferrule
        const yokeLathePts = [
          new THREE.Vector2(0.0, -0.085),
          new THREE.Vector2(0.056, -0.085),
          new THREE.Vector2(0.064, -0.04),
          new THREE.Vector2(0.078, 0.045),
          new THREE.Vector2(0.086, 0.10),
          new THREE.Vector2(0.0, 0.10),
        ];
        const yokeGeo = new THREE.LatheGeometry(yokeLathePts, 24);
        const collarGeo = new THREE.TorusGeometry(0.063, 0.014, 12, 28);
        collarGeo.rotateX(Math.PI / 2);
        disposableGeos.push(yokeGeo, collarGeo);

        const yokeMesh = new THREE.Mesh(yokeGeo, steelMat);
        headsetGroup.add(yokeMesh);
        const collarMesh = new THREE.Mesh(collarGeo, goldAccentMat);
        collarMesh.position.y = -0.052;
        headsetGroup.add(collarMesh);

        // Symmetrical surgical-steel acoustic binaural ear tubes arching cleanly outside upper-left lobe
        const armLeftCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-0.020, 0.075, 0.0),
          new THREE.Vector3(-0.16, 0.25, -0.02),
          new THREE.Vector3(-0.23, 0.52, -0.03),
          new THREE.Vector3(-0.16, 0.74, -0.01),
          new THREE.Vector3(-0.08, 0.79, 0.0),
        ]);
        const armRightCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(0.020, 0.075, 0.0),
          new THREE.Vector3(0.16, 0.25, 0.02),
          new THREE.Vector3(0.23, 0.52, 0.03),
          new THREE.Vector3(0.16, 0.74, 0.01),
          new THREE.Vector3(0.08, 0.79, 0.0),
        ]);
        const springCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-0.15, 0.26, -0.02),
          new THREE.Vector3(0.0, 0.17, 0.0),
          new THREE.Vector3(0.15, 0.26, 0.02),
        ]);

        const armLeftGeo = new THREE.TubeGeometry(armLeftCurve, 28, 0.029, 12, false);
        const armRightGeo = new THREE.TubeGeometry(armRightCurve, 28, 0.029, 12, false);
        const springGeo = new THREE.TubeGeometry(springCurve, 18, 0.017, 10, false);
        disposableGeos.push(armLeftGeo, armRightGeo, springGeo);

        headsetGroup.add(new THREE.Mesh(armLeftGeo, steelMat));
        headsetGroup.add(new THREE.Mesh(armRightGeo, steelMat));
        headsetGroup.add(new THREE.Mesh(springGeo, goldAccentMat));

        // Lathed olive soft-seal silicone ear tips oriented directly along binaural end tangents
        const tipLathePts = [
          new THREE.Vector2(0.0, 0.0),
          new THREE.Vector2(0.036, 0.01),
          new THREE.Vector2(0.056, 0.045),
          new THREE.Vector2(0.052, 0.085),
          new THREE.Vector2(0.024, 0.115),
          new THREE.Vector2(0.0, 0.12),
        ];
        const tipGeo = new THREE.LatheGeometry(tipLathePts, 18);
        const tipCollarGeo = new THREE.CylinderGeometry(0.036, 0.036, 0.024, 16);
        disposableGeos.push(tipGeo, tipCollarGeo);

        const buildEarTip = (curve: THREE.CatmullRomCurve3) => {
          const endPt = curve.getPoint(1);
          const endTan = curve.getTangent(1).normalize();
          const tipGroup = new THREE.Group();
          tipGroup.position.copy(endPt);
          tipGroup.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), endTan);
          const sleeve = new THREE.Mesh(tipCollarGeo, steelMat);
          const olive = new THREE.Mesh(tipGeo, tipMat);
          olive.position.y = 0.008;
          tipGroup.add(sleeve, olive);
          return tipGroup;
        };
        headsetGroup.add(buildEarTip(armLeftCurve), buildEarTip(armRightCurve));

        scopeGroup.add(headsetGroup);
        emblemGroup.add(scopeGroup);
      }

      if (showOrbitals) {
        const configs = [
          { radius: 1.56, tube: 0.009, color: '#C8102E', opacity: 0.22, tiltX: 0.18, tiltZ: 0.14, speed: 0.24 },
          { radius: 1.68, tube: 0.007, color: '#FF758F', opacity: 0.14, tiltX: -0.16, tiltZ: -0.18, speed: -0.18 },
        ];
        for (const cfg of configs) {
          const rGeo = new THREE.TorusGeometry(cfg.radius, cfg.tube, 16, 128);
          const rMat = new THREE.MeshPhysicalMaterial({
            color: new THREE.Color(cfg.color),
            emissive: new THREE.Color(cfg.color),
            emissiveIntensity: 0.45,
            roughness: 0.2,
            metalness: 0.35,
            transparent: true,
            opacity: cfg.opacity,
          });
          const rMesh = new THREE.Mesh(rGeo, rMat);
          rMesh.rotation.set(cfg.tiltX, 0, cfg.tiltZ);
          scene.add(rMesh);
          ringItems.push({
            mesh: rMesh,
            geo: rGeo,
            mat: rMat,
            baseScale: 1,
            tiltX: cfg.tiltX,
            tiltZ: cfg.tiltZ,
            speed: cfg.speed,
          });
        }
      }

      // Studio Accent Lights (complement PMREM reflections and respond to the heartbeat)
      keyLight = new THREE.DirectionalLight('#FFF5F7', usePMREM ? 2.4 : 2.9);
      keyLight.position.set(-3.2, 4.2, 4.8);
      scene.add(keyLight);

      if (!usePMREM) {
        const fillLight = new THREE.DirectionalLight('#FFD6DE', 1.2);
        fillLight.position.set(3.5, 2.2, 3.8);
        scene.add(fillLight);
      }

      const rimLight = new THREE.DirectionalLight('#FF4D6D', 1.9);
      rimLight.position.set(3.8, -1.6, -3.2);
      scene.add(rimLight);

      heartGlowLight = new THREE.PointLight('#FF2A4F', 1.4, 8.0);
      heartGlowLight.position.set(0, 0.15, 2.2);
      scene.add(heartGlowLight);
    } catch {
      try {
        envRT?.dispose();
        renderer.dispose();
        if (canvas.parentElement === container) {
          container.removeChild(canvas);
        }
      } catch {
        // ignore cleanup errors
      }
      setUseFallback(true);
      return;
    }

    const startTime = performance.now();
    let cycleCompletedFired = false;
    let currentHoverX = 0;
    let currentHoverY = 0;
    let isVisible = true;
    let isTabHidden = typeof document !== 'undefined' ? document.hidden : false;
    let lastRenderTs = 0;

    let io: IntersectionObserver | null = null;
    if (typeof IntersectionObserver !== 'undefined') {
      io = new IntersectionObserver(
        (entries) => {
          isVisible = entries[0]?.isIntersecting ?? true;
        },
        { threshold: 0.05 }
      );
      io.observe(container);
    }
    const handleVisibility = () => {
      isTabHidden = document.hidden;
    };
    document.addEventListener('visibilitychange', handleVisibility);

    const tick = (now: number) => {
      if (disposed || !renderer) return;
      animId = window.requestAnimationFrame(tick);

      if (!isVisible || isTabHidden) return;
      // Small navbar hearts run smoothly at ~36fps while hero showcase runs full rate
      if (pixelSize < 64 && lastRenderTs && now - lastRenderTs < 27) {
        return;
      }
      lastRenderTs = now;

      const activeMode = modeRef.current;
      const cycleDurationSec = activeMode === 'repeat-2' ? 2.0 : 2.3;
      const elapsedSec = (now - startTime) / 1000;

      // Determine slow physiological heartbeat phase
      let phase = (elapsedSec % cycleDurationSec) / cycleDurationSec;
      if (activeMode === 'repeat-2') {
        const totalRepeats = elapsedSec / cycleDurationSec;
        if (totalRepeats >= 2.0) {
          phase = 0.99;
          if (!cycleCompletedFired) {
            cycleCompletedFired = true;
            window.setTimeout(() => {
              onCycleCompleteRef.current?.();
            }, 350);
          }
        }
      }

      const beat = cardiacBeatEnvelope(phase);

      // Anisotropic volumetric systolic swell (plumps forward and outward organically)
      const sx = 1.0 + 0.085 * beat;
      const sy = 1.0 + 0.068 * beat;
      const sz = 1.0 + 0.115 * beat;
      heartMesh.scale.set(sx, sy, sz);

      // Inner ruby luminance surge on each beat
      const beatBoost = activeMode === 'loop' ? 1.25 : 1.0;
      heartMat.emissiveIntensity = 0.16 + 0.48 * beat * beatBoost;
      heartGlowLight.intensity = 1.2 + 2.2 * beat * beatBoost;
      keyLight.intensity = 2.3 + 0.55 * beat;

      // Smooth pointer tilt interpolation
      const targetHX = pointerTargetRef.current.hovered ? pointerTargetRef.current.x * 0.40 : 0;
      const targetHY = pointerTargetRef.current.hovered ? pointerTargetRef.current.y * 0.26 : 0;
      currentHoverX += (targetHX - currentHoverX) * 0.08;
      currentHoverY += (targetHY - currentHoverY) * 0.08;

      // Graceful unified 3D emblem showcase yaw & levitation (heart + stethoscope locked in sync)
      const yawAmplitude = showOrbitals ? 0.36 : 0.28;
      const yawSpeed = showOrbitals ? 0.68 : 0.78;
      emblemGroup.rotation.y = Math.sin(elapsedSec * yawSpeed) * yawAmplitude + currentHoverX;
      emblemGroup.rotation.x = 0.06 + Math.cos(elapsedSec * 0.56) * 0.055 - currentHoverY;
      emblemGroup.rotation.z = Math.sin(elapsedSec * 0.44) * 0.032;
      emblemGroup.position.y = Math.sin(elapsedSec * 1.25) * 0.028 + 0.012 * beat;

      // Subtle auscultation radial recoil + glowing sapphire acoustic pulse wave on chestpiece
      if (chestPieceGroup) {
        chestPieceGroup.position
          .copy(chestRestPos)
          .addScaledVector(chestOutDir, 0.028 * beat);
      }
      if (diaphragmMat) {
        diaphragmMat.emissiveIntensity = 0.08 + 0.32 * beat;
      }
      if (acousticRingMesh && acousticRingMat) {
        acousticRingMesh.scale.setScalar(0.95 + 0.38 * beat);
        acousticRingMat.opacity = 0.14 + 0.66 * beat;
      }

      // Animate orbital crystal rings in sync with heartbeat
      for (let i = 0; i < ringItems.length; i++) {
        const item = ringItems[i];
        item.mesh.rotation.y = elapsedSec * item.speed;
        item.mesh.rotation.x = item.tiltX + Math.sin(elapsedSec * 0.5 + i) * 0.08;
        const rScale = 1.0 + 0.045 * beat;
        item.mesh.scale.setScalar(rScale);
        item.mat.opacity = (i === 0 ? 0.16 : 0.10) + 0.14 * beat;
      }

      try {
        renderer.render(scene, camera);
      } catch {
        disposed = true;
        window.cancelAnimationFrame(animId);
        setUseFallback(true);
      }
    };

    animId = window.requestAnimationFrame(tick);

    return () => {
      disposed = true;
      window.cancelAnimationFrame(animId);
      document.removeEventListener('visibilitychange', handleVisibility);
      if (io) io.disconnect();
      canvas.removeEventListener('webglcontextlost', handleContextLost);
      heartMat.dispose();
      for (const g of disposableGeos) g.dispose();
      for (const m of disposableMats) m.dispose();
      for (const item of ringItems) {
        item.geo.dispose();
        item.mat.dispose();
      }
      if (envRT) envRT.dispose();
      if (renderer) {
        renderer.dispose();
        if (canvas.parentElement === container) {
          container.removeChild(canvas);
        }
      }
    };
  }, [pixelSize, showOrbitals, showStethoscope, isRepeat2]);

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const ny = -(((e.clientY - rect.top) / rect.height) * 2 - 1);
    pointerTargetRef.current = { x: nx, y: ny, hovered: true };
  };

  const handlePointerLeave = () => {
    pointerTargetRef.current = { x: 0, y: 0, hovered: false };
  };

  return (
    <div
      ref={containerRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      style={{ width: pixelSize, height: pixelSize }}
      className={`relative flex items-center justify-center shrink-0 ${className}`}
    >
      {useFallback && (
        <FallbackHeartSVG size={pixelSize} animate={mode !== 'repeat-2'} showStethoscope={showStethoscope} />
      )}
    </div>
  );
};
