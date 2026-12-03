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

    // Subtle artistic sculptural proportions & centered geometric pivot
    const px = r * dx * 1.0;
    const py = (r * dy - 0.13) * 1.04;
    const pz = r * dz * 1.14;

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

  // Subtle top studio strip
  const topMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(3.6, 3.2, 3.4), side: THREE.DoubleSide });
  const topPanel = new THREE.Mesh(panelGeo, topMat);
  topPanel.position.set(0.4, 6.0, 1.5);
  topPanel.scale.set(5.0, 2.6, 1);
  topPanel.lookAt(0, 0, 0);
  envScene.add(topPanel);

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
  floorMat.dispose();
  pmrem.dispose();

  return envRT;
}

/**
 * Fallback crisp 3D-shaded SVG heart when WebGL is unavailable or reduced motion is preferred.
 */
const FallbackHeartSVG: React.FC<{ size: number; animate: boolean; showStethoscope?: boolean }> = ({
  size,
  animate,
  showStethoscope = true,
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 110 110"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={animate ? 'animate-heart-lubdub' : ''}
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="cl-heart-ruby" cx="35%" cy="28%" r="72%">
        <stop offset="0%" stopColor="#FF5A78" />
        <stop offset="32%" stopColor="#D81234" />
        <stop offset="72%" stopColor="#9E0822" />
        <stop offset="100%" stopColor="#5D0212" />
      </radialGradient>
      <linearGradient id="cl-heart-gloss" x1="20%" y1="10%" x2="60%" y2="65%">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.68" />
        <stop offset="45%" stopColor="#FFD2DA" stopOpacity="0.16" />
        <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
      </linearGradient>
      <linearGradient id="cl-steel" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#F8FAFC" />
        <stop offset="50%" stopColor="#94A3B8" />
        <stop offset="100%" stopColor="#334155" />
      </linearGradient>
    </defs>
    <path
      d="M52 87C49.8 87 47.7 86.2 45.9 84.6C26.2 67.3 13 54.9 13 37.3C13 23.8 23.3 13.5 36.4 13.5C43.8 13.5 48.8 17.1 52 22.1C55.2 17.1 60.2 13.5 67.6 13.5C80.7 13.5 91 23.8 91 37.3C91 54.9 77.8 67.3 58.1 84.6C56.3 86.2 54.2 87 52 87Z"
      fill="url(#cl-heart-ruby)"
    />
    <path
      d="M36.4 17C25.5 17 17 25.5 17 37C17 44.5 20.4 51.9 27.5 60C24.2 48.7 27.5 31.5 40.5 24C44 22 46.8 20 48.2 18.6C45.1 17.5 41.2 17 36.4 17Z"
      fill="url(#cl-heart-gloss)"
    />
    {showStethoscope && (
      <g>
        <path
          d="M28 19 C17 29, 15 61, 31 79 C46 95, 72 95, 81 79"
          stroke="#1E293B"
          strokeWidth="4.2"
          strokeLinecap="round"
        />
        <path
          d="M28 19 C17 29, 15 61, 31 79 C46 95, 72 95, 81 79"
          stroke="url(#cl-steel)"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <circle cx="28" cy="18" r="3.4" fill="url(#cl-steel)" />
        <circle cx="83" cy="74" r="10.5" fill="url(#cl-steel)" stroke="#0F172A" strokeWidth="1.2" />
        <circle cx="83" cy="74" r="6.8" fill="#FFF1F2" stroke="#C8102E" strokeWidth="1.2" />
        <circle cx="83" cy="74" r="2.4" fill="#C8102E" />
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
    let heartGroup: THREE.Group;
    let scopeGroup: THREE.Group | null = null;
    let chestPieceGroup: THREE.Group | null = null;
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
      envRT = buildStudioEnvironment(renderer);
      scene.environment = envRT.texture;

      camera = new THREE.PerspectiveCamera(34, 1, 0.1, 50);
      camera.position.set(0, 0.04, 5.25);

      // Detail level scales gracefully with widget size to keep navbar logos lightweight
      const detail = pixelSize >= 64 ? 5 : 3;
      const heartGeo = getSculptedHeartGeometry(detail);

      heartMat = new THREE.MeshPhysicalMaterial({
        // Keep base color white so sculpted ruby vertexColors aren't doubly darkened
        color: new THREE.Color('#FFFFFF'),
        vertexColors: true,
        roughness: 0.14,
        metalness: 0.08,
        clearcoat: 1.0,
        clearcoatRoughness: 0.045,
        sheen: 0.85,
        sheenRoughness: 0.22,
        sheenColor: new THREE.Color('#FF6484'),
        ior: 1.54,
        reflectivity: 0.94,
        emissive: new THREE.Color('#5E0414'),
        emissiveIntensity: 0.16,
        envMapIntensity: 1.4,
      });

      heartGroup = new THREE.Group();
      heartMesh = new THREE.Mesh(heartGeo, heartMat);
      heartGroup.add(heartMesh);
      scene.add(heartGroup);

      // Ultra-Premium Articulated 3D Stethoscope Cradling & Auscultating the Beating Heart
      if (showStethoscope) {
        scopeGroup = new THREE.Group();
        const segScale = pixelSize >= 64 ? 48 : 24;

        const steelMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#E2E8F0'),
          metalness: 0.94,
          roughness: 0.14,
          clearcoat: 0.88,
          clearcoatRoughness: 0.08,
          envMapIntensity: 1.65,
        });
        const goldAccentMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#D4AF37'),
          metalness: 0.92,
          roughness: 0.18,
          clearcoat: 0.8,
          envMapIntensity: 1.5,
        });
        const tubeMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#181B22'),
          metalness: 0.14,
          roughness: 0.34,
          clearcoat: 0.7,
          clearcoatRoughness: 0.16,
          sheen: 0.45,
          sheenColor: new THREE.Color('#475569'),
        });
        const tipMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#FFF5F7'),
          roughness: 0.2,
          metalness: 0.05,
          clearcoat: 0.9,
        });
        diaphragmMat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color('#FFF1F2'),
          emissive: new THREE.Color('#E11D48'),
          emissiveIntensity: 0.35,
          metalness: 0.12,
          roughness: 0.08,
          clearcoat: 1.0,
          ior: 1.5,
          transparent: true,
          opacity: 0.92,
        });
        disposableMats.push(steelMat, goldAccentMat, tubeMat, tipMat, diaphragmMat);

        // Acoustic elastomer tubing cradling beneath the apex from left yoke to chestpiece
        const mainTubeCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-1.12, 0.36, 0.18),
          new THREE.Vector3(-1.32, -0.34, 0.34),
          new THREE.Vector3(-0.98, -1.04, 0.42),
          new THREE.Vector3(-0.08, -1.28, 0.48),
          new THREE.Vector3(0.68, -0.96, 0.62),
          new THREE.Vector3(0.84, -0.44, 0.80),
        ]);
        const mainTubeGeo = new THREE.TubeGeometry(mainTubeCurve, segScale, 0.052, 14, false);
        disposableGeos.push(mainTubeGeo);
        scopeGroup.add(new THREE.Mesh(mainTubeGeo, tubeMat));

        // Left & right titanium binaural headset arms arching softly near the upper-left flank
        const armLeftCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-1.12, 0.36, 0.18),
          new THREE.Vector3(-1.26, 0.86, 0.04),
          new THREE.Vector3(-0.94, 1.18, -0.18),
        ]);
        const armRightCurve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-1.12, 0.36, 0.18),
          new THREE.Vector3(-0.92, 0.82, 0.36),
          new THREE.Vector3(-0.56, 1.10, 0.22),
        ]);
        const armLeftGeo = new THREE.TubeGeometry(armLeftCurve, 22, 0.028, 10, false);
        const armRightGeo = new THREE.TubeGeometry(armRightCurve, 22, 0.028, 10, false);
        disposableGeos.push(armLeftGeo, armRightGeo);
        scopeGroup.add(new THREE.Mesh(armLeftGeo, steelMat));
        scopeGroup.add(new THREE.Mesh(armRightGeo, steelMat));

        // Brushed titanium + gold Y-yoke collar
        const yokeGeo = new THREE.CylinderGeometry(0.056, 0.062, 0.16, 16);
        const collarGeo = new THREE.CylinderGeometry(0.066, 0.066, 0.04, 16);
        disposableGeos.push(yokeGeo, collarGeo);
        const yokeMesh = new THREE.Mesh(yokeGeo, steelMat);
        yokeMesh.position.set(-1.12, 0.36, 0.18);
        yokeMesh.rotation.z = 0.25;
        scopeGroup.add(yokeMesh);
        const collarMesh = new THREE.Mesh(collarGeo, goldAccentMat);
        collarMesh.position.set(-1.14, 0.30, 0.19);
        collarMesh.rotation.z = 0.25;
        scopeGroup.add(collarMesh);

        // Pearlescent silicone ear tips
        const tipGeo = new THREE.SphereGeometry(0.056, 14, 14);
        disposableGeos.push(tipGeo);
        const tipL = new THREE.Mesh(tipGeo, tipMat);
        tipL.position.set(-0.94, 1.18, -0.18);
        const tipR = new THREE.Mesh(tipGeo, tipMat);
        tipR.position.set(-0.56, 1.10, 0.22);
        scopeGroup.add(tipL, tipR);

        // Dual-Head Surgical Steel Chestpiece hovering gently against the heart's lower-right wall
        chestPieceGroup = new THREE.Group();
        chestPieceGroup.position.set(0.84, -0.36, 0.84);
        chestPieceGroup.lookAt(0.18, -0.12, 0.15);

        const drumGeo = new THREE.CylinderGeometry(0.28, 0.31, 0.11, 32);
        drumGeo.rotateX(Math.PI / 2);
        const bezelRingGeo = new THREE.TorusGeometry(0.295, 0.024, 14, 36);
        const bellBackGeo = new THREE.CylinderGeometry(0.15, 0.22, 0.09, 24);
        bellBackGeo.rotateX(Math.PI / 2);
        const memGeo = new THREE.CylinderGeometry(0.265, 0.265, 0.02, 32);
        memGeo.rotateX(Math.PI / 2);
        const stemGeo = new THREE.CylinderGeometry(0.044, 0.056, 0.19, 16);
        const ringPulseGeo = new THREE.TorusGeometry(0.32, 0.014, 10, 42);
        disposableGeos.push(drumGeo, bezelRingGeo, bellBackGeo, memGeo, stemGeo, ringPulseGeo);

        const drumMesh = new THREE.Mesh(drumGeo, steelMat);
        const bezelMesh = new THREE.Mesh(bezelRingGeo, goldAccentMat);
        bezelMesh.position.z = 0.05;
        const bellMesh = new THREE.Mesh(bellBackGeo, steelMat);
        bellMesh.position.z = -0.08;
        const memMesh = new THREE.Mesh(memGeo, diaphragmMat);
        memMesh.position.z = 0.058;
        const stemMesh = new THREE.Mesh(stemGeo, goldAccentMat);
        stemMesh.position.set(0.0, -0.16, -0.02);

        acousticRingMat = new THREE.MeshBasicMaterial({
          color: new THREE.Color('#FF4D6D'),
          transparent: true,
          opacity: 0.45,
        });
        disposableMats.push(acousticRingMat);
        acousticRingMesh = new THREE.Mesh(ringPulseGeo, acousticRingMat);
        acousticRingMesh.position.z = 0.075;

        chestPieceGroup.add(drumMesh, bezelMesh, bellMesh, memMesh, stemMesh, acousticRingMesh);
        scopeGroup.add(chestPieceGroup);
        scene.add(scopeGroup);
      }

      if (showOrbitals) {
        const configs = [
          { radius: 1.44, tube: 0.011, color: '#C8102E', opacity: 0.34, tiltX: 1.18, tiltZ: 0.38, speed: 0.28 },
          { radius: 1.58, tube: 0.008, color: '#FF758F', opacity: 0.26, tiltX: -1.06, tiltZ: -0.45, speed: -0.21 },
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
      keyLight = new THREE.DirectionalLight('#FFF5F7', 2.4);
      keyLight.position.set(-3.2, 4.2, 4.8);
      scene.add(keyLight);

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
      const sx = 1.0 + 0.095 * beat;
      const sy = 1.0 + 0.072 * beat;
      const sz = 1.0 + 0.132 * beat;
      heartMesh.scale.set(sx, sy, sz);

      // Inner ruby luminance surge on each beat
      const beatBoost = activeMode === 'loop' ? 1.25 : 1.0;
      heartMat.emissiveIntensity = 0.16 + 0.48 * beat * beatBoost;
      heartGlowLight.intensity = 1.2 + 2.2 * beat * beatBoost;
      keyLight.intensity = 2.3 + 0.55 * beat;

      // Smooth pointer tilt interpolation
      const targetHX = pointerTargetRef.current.hovered ? pointerTargetRef.current.x * 0.42 : 0;
      const targetHY = pointerTargetRef.current.hovered ? pointerTargetRef.current.y * 0.28 : 0;
      currentHoverX += (targetHX - currentHoverX) * 0.08;
      currentHoverY += (targetHY - currentHoverY) * 0.08;

      // Graceful slow 3D showcase yaw & levitation
      const yawAmplitude = showOrbitals ? 0.52 : 0.38;
      const yawSpeed = showOrbitals ? 0.72 : 0.82;
      heartGroup.rotation.y = Math.sin(elapsedSec * yawSpeed) * yawAmplitude + currentHoverX;
      heartGroup.rotation.x = 0.08 + Math.cos(elapsedSec * 0.58) * 0.07 - currentHoverY;
      heartGroup.rotation.z = Math.sin(elapsedSec * 0.46) * 0.04;
      heartGroup.position.y = Math.sin(elapsedSec * 1.25) * 0.032 + 0.015 * beat;

      // Sync articulated 3D stethoscope rotation, chestpiece auscultation pressure & acoustic pulse ripple
      if (scopeGroup) {
        scopeGroup.rotation.y = heartGroup.rotation.y * 0.65 + Math.sin(elapsedSec * 0.52) * 0.08;
        scopeGroup.rotation.x = heartGroup.rotation.x * 0.65;
        scopeGroup.position.y = -Math.sin(elapsedSec * 1.25) * 0.022;
      }
      if (chestPieceGroup) {
        const chestPush = 0.035 * beat;
        chestPieceGroup.position.set(0.84 - chestPush * 0.5, -0.36 + Math.sin(elapsedSec * 1.8) * 0.014, 0.84 + chestPush);
      }
      if (diaphragmMat) {
        diaphragmMat.emissiveIntensity = 0.25 + 0.95 * beat;
      }
      if (acousticRingMesh && acousticRingMat) {
        acousticRingMesh.scale.setScalar(0.95 + 0.42 * beat);
        acousticRingMat.opacity = 0.12 + 0.68 * beat;
      }

      // Animate orbital crystal rings in sync with heartbeat
      for (let i = 0; i < ringItems.length; i++) {
        const item = ringItems[i];
        item.mesh.rotation.y = elapsedSec * item.speed;
        item.mesh.rotation.x = item.tiltX + Math.sin(elapsedSec * 0.5 + i) * 0.12;
        const rScale = 1.0 + 0.055 * beat;
        item.mesh.scale.setScalar(rScale);
        item.mat.opacity = (i === 0 ? 0.30 : 0.22) + 0.22 * beat;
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
