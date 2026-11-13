import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { decodeBlenderGLB } from './blender-assets.js';

export function createStoryController(canvas, calloutContainer) {
    if (!canvas) return null;

    try {
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        if (!gl) return null;
    } catch (_) {
        // A blocked or unavailable WebGL context leaves the rest of the page usable.
        return null;
    }

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Scene & Camera
    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x061f21, 0.015);

    const camera = new THREE.PerspectiveCamera(40, canvas.clientWidth / Math.max(1, canvas.clientHeight), 0.1, 50);

    // Renderer
    const renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        antialias: true,
        powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.25;

    // Lighting
    const ambientLight = new THREE.AmbientLight(0xdcfce7, 1.1);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(0x2dd4bf, 3.2);
    keyLight.position.set(3.5, 4.2, 4.0);
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0x38bdf8, 1.8);
    fillLight.position.set(-4.0, 2.5, 3.0);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight(0xfacc15, 1.5);
    rimLight.position.set(0.0, -3.5, 2.5);
    scene.add(rimLight);

    // Model group
    const worldGroup = new THREE.Group();
    scene.add(worldGroup);

    // 10-Point Cinematic Spline Camera Choreography
    const camCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(2.15, 1.05, 1.60),   // 0.00: Arriving at Raspberry Pi 5 board
        new THREE.Vector3(1.68, 0.72, 1.22),   // 0.12: Dwell over Broadcom SoC heatsink & GPIO pins
        new THREE.Vector3(1.15, 0.52, 1.08),   // 0.24: Close-up on Ethernet RJ45 & blinking status LEDs
        new THREE.Vector3(0.55, 0.65, 1.55),   // 0.38: Flying alongside WebRTC fiber optic conduit
        new THREE.Vector3(0.00, 0.70, 1.70),   // 0.50: Midway along P2P Data Conduit & floating data packets
        new THREE.Vector3(-0.95, 0.85, 1.65),  // 0.62: Approaching industrial DIN-rail Linux Gateway
        new THREE.Vector3(-1.75, 1.10, 1.45),  // 0.74: Orbiting DIN Gateway, cooling fins & SMA antenna
        new THREE.Vector3(-0.85, 1.25, -1.25), // 0.86: Swooping up towards holographic terminal display
        new THREE.Vector3(0.00, 1.15, -1.65),  // 0.95: Approaching curved Web Terminal
        new THREE.Vector3(0.00, 1.08, -1.60)   // 1.00: Perfectly centered in front of live Web Terminal!
    ]);

    const lookCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.95, 0.18, 0.25),   // 0.00: Center Raspberry Pi 5
        new THREE.Vector3(0.95, 0.18, 0.25),   // 0.12: Lock onto Broadcom SoC
        new THREE.Vector3(0.90, 0.16, 0.30),   // 0.24: Lock onto Ethernet jack & LEDs
        new THREE.Vector3(0.40, 0.14, 0.20),   // 0.38: Look down fiber optic conduit
        new THREE.Vector3(0.00, 0.12, 0.15),   // 0.50: Center P2P Data Conduit
        new THREE.Vector3(-0.85, 0.28, 0.22),  // 0.62: Look towards Gateway
        new THREE.Vector3(-1.25, 0.35, 0.25),  // 0.74: Center DIN-rail Linux Gateway
        new THREE.Vector3(-0.40, 0.65, -0.35), // 0.86: Look up towards Holographic Terminal
        new THREE.Vector3(0.00, 0.82, -0.55),  // 0.95: Lock onto Live Web Terminal prompt
        new THREE.Vector3(0.00, 0.82, -0.55)   // 1.00: Lock onto Live Web Terminal prompt
    ]);

    // Active animated object references
    let ledAct = null;
    let ledEth = null;
    let dataPackets = null;
    let terminalPane = null;

    // Glowing data packet particle arc
    const packetCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.95, 0.22, 0.25),
        new THREE.Vector3(0.45, 0.35, 0.20),
        new THREE.Vector3(0.00, 0.38, 0.15),
        new THREE.Vector3(-0.65, 0.42, 0.20),
        new THREE.Vector3(-1.25, 0.45, 0.25)
    ]);
    const pktCount = 8;
    const pktGroup = new THREE.Group();
    const pktGeo = new THREE.SphereGeometry(0.022, 8, 8);
    const pktMeshes = [];
    for (let i = 0; i < pktCount; i++) {
        const pktMat = new THREE.MeshBasicMaterial({
            color: i % 2 === 0 ? 0x2dd4bf : 0xd7ef73,
            transparent: true,
            opacity: 0.85,
            blending: THREE.AdditiveBlending
        });
        const m = new THREE.Mesh(pktGeo, pktMat);
        pktGroup.add(m);
        pktMeshes.push({ mesh: m, phase: i / pktCount });
    }
    worldGroup.add(pktGroup);

    // Load Blender 3D Model
    try {
        const loader = new GLTFLoader();
        const buffer = decodeBlenderGLB();
        loader.parse(buffer, '', (gltf) => {
            const obj = gltf.scene;
            worldGroup.add(obj);

            obj.traverse((child) => {
                if (child.isMesh) {
                    if (child.name === 'RPi_LED_Act') ledAct = child;
                    if (child.name === 'RPi_Eth_LED_Act') ledEth = child;
                    if (child.name === 'Conduit_DataPackets') dataPackets = child;
                    if (child.name.startsWith('Terminal_')) terminalPane = child;
                }
            });

            canvas.classList.add('is-ready');
        }, (err) => {
            console.warn('3D model load error:', err);
        });
    } catch (e) {
        console.warn('3D loader failed:', e);
    }

    // Hotspot callout pins projection
    const anchors = {
        pi: [0.95, 0.22, 0.25],
        tunnel: [0.0, 0.18, 0.15],
        gateway: [-1.25, 0.42, 0.25],
        terminal: [0.0, 0.85, -0.55]
    };

    const pinElements = calloutContainer ? {
        pi: calloutContainer.querySelector('[data-pin="pi"]'),
        tunnel: calloutContainer.querySelector('[data-pin="tunnel"]'),
        gateway: calloutContainer.querySelector('[data-pin="gateway"]'),
        terminal: calloutContainer.querySelector('[data-pin="terminal"]')
    } : {};

    const projVec = new THREE.Vector3();
    function updateCalloutPins(step, p) {
        if (!calloutContainer) return;
        const activeMap = {
            0: ['pi'],
            1: ['tunnel'],
            2: ['gateway'],
            3: ['terminal']
        };
        const activeSet = new Set(activeMap[step] || ['pi']);

        Object.entries(pinElements).forEach(([key, el]) => {
            if (!el) return;
            const isActive = activeSet.has(key);
            el.classList.toggle('is-active', isActive);

            const anchor = anchors[key];
            if (!anchor) return;
            projVec.set(...anchor);
            projVec.project(camera);

            const x = Math.min(92, Math.max(8, (projVec.x * 0.5 + 0.5) * 100)).toFixed(1) + '%';
            const y = Math.min(88, Math.max(12, (-projVec.y * 0.5 + 0.5) * 100)).toFixed(1) + '%';

            el.style.left = x;
            el.style.top = y;
        });
    }

    // Theme Lighting Sync
    function updateThemeLighting(theme) {
        const isDark = theme === 'dark' || document.documentElement.dataset.theme === 'dark';
        if (isDark) {
            ambientLight.color.setHex(0xdcfce7);
            ambientLight.intensity = 1.0;
            keyLight.color.setHex(0x2dd4bf);
            keyLight.intensity = 3.2;
            fillLight.color.setHex(0x38bdf8);
            fillLight.intensity = 1.8;
            scene.fog.color.setHex(0x061f21);
            renderer.toneMappingExposure = 1.25;
        } else {
            ambientLight.color.setHex(0xffffff);
            ambientLight.intensity = 1.4;
            keyLight.color.setHex(0x0f766e);
            keyLight.intensity = 2.4;
            fillLight.color.setHex(0x0284c7);
            fillLight.intensity = 1.4;
            scene.fog.color.setHex(0x0a2628);
            renderer.toneMappingExposure = 1.1;
        }
    }
    window.addEventListener('themeChanged', (e) => updateThemeLighting(e.detail?.theme));
    updateThemeLighting(document.documentElement.dataset.theme);

    // Parallax mouse interaction
    let mouseParallaxX = 0;
    let mouseParallaxY = 0;
    window.addEventListener('mousemove', (e) => {
        if (reducedMotion) return;
        const relX = (e.clientX / window.innerWidth) - 0.5;
        const relY = (e.clientY / window.innerHeight) - 0.5;
        mouseParallaxX = relX * 0.22;
        mouseParallaxY = -relY * 0.16;
    }, { passive: true });

    // Resize handler
    function onResize() {
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;
        if (!width || !height) return;
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height, false);
    }
    window.addEventListener('resize', onResize);
    onResize();

    // Scroll progress controller
    let targetProgress = 0;
    let currentProgress = 0;
    const interpolatedCamPos = new THREE.Vector3();
    const interpolatedLookTarget = new THREE.Vector3();
    const clock = new THREE.Clock();

    function setProgress(progress) {
        targetProgress = THREE.MathUtils.clamp(progress, 0, 1);
    }

    // Main animation loop
    function animate() {
        requestAnimationFrame(animate);

        const delta = clock.getDelta();
        const elapsed = clock.getElapsedTime();

        // Smooth physical damping towards target scroll progress (like a video flythrough)
        const lerpFactor = Math.min(1, delta * 5.5);
        currentProgress += (targetProgress - currentProgress) * lerpFactor;
        const p = THREE.MathUtils.clamp(currentProgress, 0, 1);
        const step = Math.min(3, Math.floor(p * 4));

        // Evaluate camera position & lookAt along splines
        camCurve.getPoint(p, interpolatedCamPos);
        lookCurve.getPoint(p, interpolatedLookTarget);

        camera.position.set(
            interpolatedCamPos.x + mouseParallaxX,
            interpolatedCamPos.y + mouseParallaxY,
            interpolatedCamPos.z
        );
        camera.lookAt(interpolatedLookTarget);

        // Micro-animations
        if (ledAct) {
            ledAct.visible = Math.sin(elapsed * 10.0) > 0.1;
        }
        if (ledEth) {
            ledEth.visible = Math.sin(elapsed * 19.0) * Math.cos(elapsed * 23.0) > 0.05;
        }
        if (dataPackets?.material) {
            const pulse = 0.5 + 0.5 * Math.sin(elapsed * 4.0);
            dataPackets.material.emissiveIntensity = 2.0 + pulse * 3.0;
        }
        if (terminalPane && !reducedMotion) {
            terminalPane.position.y = Math.sin(elapsed * 1.8) * 0.012;
        }

        // Streaming data packets along conduit
        pktMeshes.forEach(({ mesh, phase }) => {
            const t = (elapsed * 0.45 + phase) % 1;
            packetCurve.getPoint(t, mesh.position);
            mesh.scale.setScalar(0.7 + Math.sin(t * Math.PI) * 0.6);
        });

        updateCalloutPins(step, p);
        renderer.render(scene, camera);
    }

    animate();

    return {
        setProgress,
        destroy() {
            window.removeEventListener('resize', onResize);
            renderer.dispose();
        }
    };
}

export function setupStory() {
    const story = document.getElementById('story');
    if (!story) return;

    const canvas = document.getElementById('story-canvas');
    const calloutContainer = document.getElementById('stage-callouts');
    const progressBar = document.getElementById('story-progress-bar');
    const camMode = document.getElementById('hud-camera-mode');
    const captionText = document.getElementById('story-caption-text');
    const stepBadge = document.getElementById('story-step-badge');
    const stepPills = Array.from(story.querySelectorAll('.step-pill'));
    const articles = Array.from(story.querySelectorAll('article[data-story-step]'));

    const captions = [
        'Khởi tạo thiết bị biên · Agent & SoC phần cứng Raspberry Pi 5',
        'WebRTC DataChannel · Kết nối P2P trực tiếp qua NAT (0 Ports)',
        'Hạ tầng Relay độc lập · Private COTURN & Sovereign DTLS E2EE',
        'Web Terminal tương tác · Full PTY Shell & Quản lý Fleet Linux'
    ];

    const badges = [
        'BƯỚC 01 / 04',
        'BƯỚC 02 / 04',
        'BƯỚC 03 / 04',
        'BƯỚC 04 / 04'
    ];

    const getCamHud = (p) => {
        if (p < 0.25) return 'CAM 01A · ZOOM CẬN CẢNH RASPBERRY PI 5 (BCM2712)';
        if (p < 0.50) return 'CAM 02 · BAY DỌC ỐNG DẪN P2P TUNNEL (0 PORTS · 14MS)';
        if (p < 0.75) return 'CAM 03 · TIẾP CẬN DIN-RAIL RELAY GATEWAY & COTURN E2EE';
        return 'CAM 04 · MÀN HÌNH HOLOGRAPHIC WEB TERMINAL & FLEET';
    };

    let controller = null;
    try {
        controller = createStoryController(canvas, calloutContainer);
    } catch (e) {
        console.warn('Story 3D controller failed:', e);
    }

    let lastStep = -1;
    let lastHud = '';

    const applyStoryProgress = (rawProgress) => {
        const progress = Math.max(0, Math.min(1, rawProgress));
        const step = Math.min(3, Math.floor(progress * 4));

        story.style.setProperty('--story-progress', progress.toFixed(4));
        if (progressBar) {
            progressBar.style.width = (progress * 100).toFixed(1) + '%';
        }

        if (step !== lastStep) {
            lastStep = step;
            story.dataset.step = String(step);

            stepPills.forEach((pill, idx) => {
                const active = idx === step;
                pill.classList.toggle('is-active', active);
            });

            articles.forEach((art, idx) => {
                art.setAttribute('aria-hidden', idx === step ? 'false' : 'true');
            });

            if (captionText) captionText.textContent = captions[step] || '';
            if (stepBadge) stepBadge.textContent = badges[step] || '';
        }

        const nextHud = getCamHud(progress);
        if (camMode && nextHud !== lastHud) {
            lastHud = nextHud;
            camMode.textContent = nextHud;
        }

        controller?.setProgress(progress);
    };

    const computeProgress = () => {
        const totalScrollable = Math.max(1, story.offsetHeight - window.innerHeight);
        return (window.scrollY - story.offsetTop) / totalScrollable;
    };

    const onScroll = () => {
        applyStoryProgress(computeProgress());
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    applyStoryProgress(computeProgress());

    // Click step pills to scroll smoothly to that chapter
    stepPills.forEach((pill, idx) => {
        pill.addEventListener('click', () => {
            const totalScrollable = Math.max(1, story.offsetHeight - window.innerHeight);
            const targetY = story.offsetTop + (idx / 4) * totalScrollable + 20;
            window.scrollTo({ top: targetY, behavior: 'smooth' });
        });
    });

    // Click callout pins
    const pins = calloutContainer ? calloutContainer.querySelectorAll('.callout-pin') : [];
    pins.forEach((pin) => {
        pin.addEventListener('click', () => {
            const pinType = pin.dataset.pin;
            const stepMap = { pi: 0, tunnel: 1, gateway: 2, terminal: 3 };
            const idx = stepMap[pinType] ?? 0;
            const totalScrollable = Math.max(1, story.offsetHeight - window.innerHeight);
            const targetY = story.offsetTop + (idx / 4) * totalScrollable + 20;
            window.scrollTo({ top: targetY, behavior: 'smooth' });
        });
    });

    // Click scroll-cue
    const cue = document.querySelector('.scroll-cue');
    if (cue) {
        cue.addEventListener('click', (e) => {
            e.preventDefault();
            const targetY = story.offsetTop + 10;
            window.scrollTo({ top: targetY, behavior: 'smooth' });
        });
    }
}
