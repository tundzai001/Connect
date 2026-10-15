const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-5-5 5 5-5 5"/></svg>';
const dashboard = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>';
const terminal = '<svg viewBox="0 0 24 24" aria-hidden="true"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>';

export function renderLandingTemplate(logoUrl = '/assets/aitogy.png') {
    return `
    <a class="skip-link" href="#main">Bỏ qua đến nội dung chính</a>
    <header class="site-header"><div class="header-inner">
        <a class="brand" href="/" aria-label="Aitogy Connect — Trang chủ">
            <span class="brand-plate"><img src="${logoUrl}" width="759" height="329" alt="Aitogy"></span>
            <span class="brand-rule" aria-hidden="true"></span>
            <span class="brand-product"><strong>Connect</strong><small>Điều khiển từ xa</small></span>
        </a>
        <nav class="desktop-nav" aria-label="Điều hướng chính">
            <a href="/" aria-current="page">Trang chủ</a>
            <a href="/about">Giới thiệu</a>
            <a href="/devices">Thiết bị</a>
            <a href="/dashboard">Dashboard</a>
        </nav>
        <div class="header-actions">
            <button class="icon-button theme-switch" id="theme-toggle" type="button" aria-label="Chuyển giao diện tối" aria-pressed="false">
                <svg class="theme-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 15.6A8.6 8.6 0 0 1 8.4 3.8 8.6 8.6 0 1 0 20.2 15.6Z"/></svg>
                <svg class="theme-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3.6"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
            </button>
            <a class="button button-ghost login-link" id="auth-link" href="/login?next=%2Fdashboard">Tài khoản</a>
            <a class="button button-primary header-cta" href="/dashboard">Vào Dashboard ${arrow}</a>
            <button class="menu-button" id="menu-toggle" type="button" aria-expanded="false" aria-controls="mobile-menu" aria-label="Mở trình đơn"><span></span><span></span><span></span></button>
        </div>
        <nav class="mobile-menu" id="mobile-menu" aria-label="Điều hướng di động" hidden>
            <a href="/" aria-current="page">Trang chủ</a>
            <a href="/about">Giới thiệu</a>
            <a href="/devices">Thiết bị</a>
            <a href="/dashboard">Dashboard</a>
            <a id="mobile-auth-link" href="/login?next=%2Fdashboard">Tài khoản</a>
        </nav>
    </div></header>
    <main id="main">
        <section class="hero" aria-labelledby="hero-title">
            <div class="hero-copy">
                <p class="eyebrow">AITOGY CONNECT <span class="eyebrow-rule" aria-hidden="true"></span> ĐIỀU KHIỂN &amp; QUẢN TRỊ TỪ XA</p>
                <h1 id="hero-title">Quản lý thiết bị Linux từ xa.<br><span>Kết nối trực tiếp, không cần mở port.</span></h1>
                <p class="hero-lead">Tương tự Raspberry Pi Connect — mở WebRTC terminal trực tiếp trong trình duyệt, theo dõi tài nguyên phần cứng và điều khiển fleet thiết bị Linux an toàn từ bất kỳ đâu.</p>
                <div class="hero-capabilities" aria-label="Tính năng chính">
                    <span>WebRTC P2P Shell</span>
                    <span>Không cần mở port</span>
                    <span>Giám sát Fleet</span>
                    <span>Mã hóa đầu cuối</span>
                </div>
                <div class="story-stepper" role="tablist" aria-label="3D Storytelling: Hành trình kết nối">
                    <button type="button" class="story-step-btn is-active" data-chapter="0" role="tab" aria-selected="true" aria-controls="story-card">
                        <span class="step-num">01</span>
                        <span class="step-label">Edge Node</span>
                    </button>
                    <button type="button" class="story-step-btn" data-chapter="1" role="tab" aria-selected="false" aria-controls="story-card">
                        <span class="step-num">02</span>
                        <span class="step-label">P2P Tunnel</span>
                    </button>
                    <button type="button" class="story-step-btn" data-chapter="2" role="tab" aria-selected="false" aria-controls="story-card">
                        <span class="step-num">03</span>
                        <span class="step-label">Relay Gateway</span>
                    </button>
                    <button type="button" class="story-step-btn" data-chapter="3" role="tab" aria-selected="false" aria-controls="story-card">
                        <span class="step-num">04</span>
                        <span class="step-label">Web Terminal</span>
                    </button>
                </div>
                <div class="story-card" id="story-card" role="tabpanel">
                    <div class="story-card-top">
                        <span class="story-badge" id="story-badge">01 / EDGE NODE</span>
                        <div class="story-card-controls">
                            <button type="button" class="btn-3d-tool is-active" id="btn-3d-autorotate" aria-pressed="true" title="Bật/Tắt xoay tự động 3D">
                                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
                                <span>Xoay 3D</span>
                            </button>
                            <button type="button" class="btn-3d-tool" id="btn-3d-reset" title="Đặt lại góc nhìn camera">
                                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M3 12h3m12 0h3M12 3v3m0 12v3"/></svg>
                                <span>Góc nhìn</span>
                            </button>
                        </div>
                    </div>
                    <h3 class="story-title" id="story-title">Raspberry Pi 5 &amp; Linux Node</h3>
                    <p class="story-desc" id="story-desc">Thiết bị biên chạy Aitogy Agent siêu nhẹ (&lt;15MB RAM). Tự động nhận diện mạng, kết nối an toàn qua WebRTC DataChannel.</p>
                    <div class="story-telemetry" id="story-telemetry" aria-live="polite">
                        <i class="dot online"></i> CPU 6% · RAM 184MB/4GB · SoC 41.5°C · Linux 6.6
                    </div>
                </div>
            </div>
            <div class="hero-visual" aria-label="Mô hình 3D Digital Twin Aitogy Connect &amp; WebRTC P2P Stream" role="region">
                <div class="visual-topline">
                    <span class="visual-mark"><i aria-hidden="true"></i> 3D DIGITAL TWIN</span>
                    <span class="visual-badge-live">BLENDER INTERACTIVE</span>
                </div>
                <!-- 3D WebGL Canvas Layer -->
                <canvas id="hero-3d-canvas" class="hero-3d-canvas" aria-label="Khung nhìn mô hình 3D tương tác"></canvas>
                <!-- 3D Interactive Hotspot Pins -->
                <div class="hotspots-layer" aria-hidden="true">
                    <button type="button" class="hotspot-pin" id="hotspot-pi" data-chapter="0" title="Xem Raspberry Pi 5 Node">
                        <span class="hotspot-core"></span>
                        <span class="hotspot-ripple"></span>
                        <span class="hotspot-tag">RPi 5 Core</span>
                    </button>
                    <button type="button" class="hotspot-pin" id="hotspot-tunnel" data-chapter="1" title="Xem WebRTC P2P Data Conduit">
                        <span class="hotspot-core"></span>
                        <span class="hotspot-ripple"></span>
                        <span class="hotspot-tag">P2P Tunnel</span>
                    </button>
                    <button type="button" class="hotspot-pin" id="hotspot-gw" data-chapter="2" title="Xem Sovereign Linux Gateway">
                        <span class="hotspot-core"></span>
                        <span class="hotspot-ripple"></span>
                        <span class="hotspot-tag">DIN Gateway</span>
                    </button>
                    <button type="button" class="hotspot-pin" id="hotspot-term" data-chapter="3" title="Xem WebRTC Browser Terminal">
                        <span class="hotspot-core"></span>
                        <span class="hotspot-ripple"></span>
                        <span class="hotspot-tag">Web Shell</span>
                    </button>
                </div>
                <!-- Fallback 2D SVG Diorama (crossfades smoothly out when 3D is ready) -->
                <svg class="terrain-art" viewBox="0 0 620 350" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                    <defs>
                        <pattern id="terrain-grid" width="34" height="34" patternUnits="userSpaceOnUse"><path d="M34 0H0V34" stroke="#ffffff" stroke-opacity=".055" fill="none"/></pattern>
                        <linearGradient id="network-flow-fill" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0f766e" stop-opacity=".35"/><stop offset="1" stop-color="#0b2427" stop-opacity=".6"/></linearGradient>
                    </defs>
                    <rect width="620" height="350" fill="url(#terrain-grid)"/>
                    <!-- Network grid & bus connections -->
                    <g fill="none" stroke="#93b8ad" stroke-opacity=".2" stroke-width="1.2">
                        <path d="M40 80h540M40 140h540M40 200h540M40 260h540"/>
                        <path d="M120 40v270M240 40v270M360 40v270M480 40v270"/>
                    </g>
                    <!-- Mesh tunnel backdrop -->
                    <path d="M-10 300C80 250 160 280 260 230c100-50 180-20 260 40 50 30 70 20 110 30v60H-10Z" fill="url(#network-flow-fill)"/>
                    <path d="M-10 300C80 250 160 280 260 230c100-50 180-20 260 40 50 30 70 20 110 30" fill="none" stroke="#2dd4bf" stroke-opacity=".4" stroke-width="1.5"/>
                    <!-- Control bus line -->
                    <path d="M140 230c80-20 150-10 240 20" stroke="#f4e2ac" stroke-width="6" stroke-linecap="round" fill="none"/>
                    <path d="M140 230c80-20 150-10 240 20" stroke="#0f766e" stroke-width="2" fill="none"/>
                    <!-- WebRTC P2P Data streams -->
                    <path class="signal-line" d="M166 140 280 215M391 100 280 215M475 190 280 215" fill="none" stroke="#5eead4" stroke-opacity=".7" stroke-width="1.8" stroke-dasharray="4 6"/>
                    <!-- Device Node Circles (Pi / Linux Edge) -->
                    <g fill="#d4f1e7" stroke="#173c42" stroke-width="3">
                        <circle class="station-dot station-dot-1" cx="166" cy="140" r="8"/>
                        <circle class="station-dot station-dot-2" cx="391" cy="100" r="8"/>
                        <circle class="station-dot station-dot-3" cx="475" cy="190" r="8"/>
                        <!-- Central Web Controller Node -->
                        <circle cx="280" cy="215" r="11" fill="#2dd4bf" stroke="#0b2427" stroke-width="3"/>
                    </g>
                    <!-- Radar / Ping Rings -->
                    <g class="radar-rings" fill="none" stroke="#5eead4" stroke-opacity=".45">
                        <circle class="radar-ring-1" cx="166" cy="140" r="17"/>
                        <circle class="radar-ring-2" cx="391" cy="100" r="17"/>
                        <circle class="radar-ring-3" cx="475" cy="190" r="17"/>
                    </g>
                </svg>
                <span class="visual-label label-water"><span class="label-dot" aria-hidden="true"></span>WebRTC Shell</span>
                <span class="visual-label label-gnss"><span class="label-dot" aria-hidden="true"></span>Raspberry Pi</span>
                <span class="visual-label label-rain"><span class="label-dot" aria-hidden="true"></span>Linux Edge</span>
                <div class="visual-footer"><span class="visual-symbol" aria-hidden="true">⌁</span><span><strong>Digital Twin 3D</strong><small>Kéo chuột để xoay · Nhấn điểm neo để xem chi tiết</small></span></div>
            </div>
        </section>
        <section class="access-section" aria-labelledby="access-title">
            <div class="section-heading"><h2 id="access-title">Truy cập nhanh</h2><span>Chọn không gian làm việc</span></div>
            <div class="access-grid">
                <a class="access-card access-map" href="/devices">
                    <div class="card-heading"><span class="access-icon">${terminal}</span><span class="destination">Truy cập trực tuyến</span><span class="card-arrow">${arrow}</span></div>
                    <h3>Thiết bị &amp; Terminal</h3>
                    <p>Xem danh sách Raspberry Pi và thiết bị Linux.<br>Mở phiên WebRTC Terminal tương tác trực tiếp qua trình duyệt.</p>
                    <div class="card-bottom"><span>Terminal · Phần cứng · Mạng</span><strong>Mở danh sách thiết bị ${arrow}</strong></div>
                </a>
                <a class="access-card access-management" href="/dashboard">
                    <div class="card-heading"><span class="access-icon">${dashboard}</span><span class="destination">Quản lý &amp; Vận hành</span><span class="card-arrow">${arrow}</span></div>
                    <h3>Dashboard</h3>
                    <p>Quản lý dự án, phân quyền người dùng và cấp token.<br>Theo dõi tài nguyên CPU, RAM, lưu lượng của toàn fleet.</p>
                    <div class="card-bottom"><span>Dự án · Người dùng · Nhật ký</span><strong>Mở Dashboard ${arrow}</strong></div>
                </a>
            </div>
        </section>
        <section class="network-section" id="network" aria-labelledby="network-title">
            <div class="section-heading">
                <h2 id="network-title">Trạng thái fleet thiết bị</h2>
                <div class="updated" id="metrics-status" role="status" aria-live="polite">
                    <span class="status-dot" aria-hidden="true"></span>
                    <span>Đang tải trạng thái fleet…</span>
                    <button type="button" id="metrics-retry" hidden>Thử lại</button>
                </div>
            </div>
            <div class="metric-grid" id="metric-grid" aria-busy="true">
                <article class="metric-card"><span>Tổng số thiết bị</span><strong id="stations-total">—</strong><p>thiết bị trong hệ thống</p></article>
                <article class="metric-card"><span><i class="dot online" aria-hidden="true"></i>Trực tuyến</span><strong id="stations-online">—</strong><p>sẵn sàng nhận lệnh</p></article>
                <article class="metric-card"><span><i class="dot stale" aria-hidden="true"></i>Dữ liệu chậm</span><strong id="stations-stale">—</strong><p>cần kiểm tra kết nối</p></article>
                <article class="metric-card"><span><i class="dot offline" aria-hidden="true"></i>Ngoại tuyến</span><strong id="stations-offline">—</strong><p>chưa có tín hiệu</p></article>
            </div>
        </section>
        <section class="about-link" aria-labelledby="about-title">
            <div>
                <h2 id="about-title">Về Aitogy Connect</h2>
                <p>Khám phá kiến trúc truyền tải WebRTC, cơ chế bảo mật không cần mở port và quản lý fleet Linux.</p>
            </div>
            <a class="button button-secondary" href="/about">Xem giới thiệu chi tiết ${arrow}</a>
        </section>
    </main>
    <footer class="site-footer">
        <div class="footer-inner">
            <div>
                <strong>AITOGY .,JSC</strong>
                <p>Công nghệ hạ tầng &amp; Điều khiển thiết bị Linux từ xa</p>
            </div>
            <address class="footer-contact" aria-label="Thông tin liên hệ Aitogy">
                <a href="tel:+84912844919">+84 912 844 919</a>
                <a href="mailto:aitogyaitogy@gmail.com">aitogyaitogy@gmail.com</a>
            </address>
            <span class="copyright">© 2026 Aitogy</span>
        </div>
    </footer>`;
}
