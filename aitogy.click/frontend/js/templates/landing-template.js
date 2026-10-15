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
                <div class="hero-actions">
                    <a class="button button-primary button-large" href="#story">Khám phá hành trình 3D ${arrow}</a>
                    <a class="button button-ghost button-large" href="/devices">Danh sách thiết bị</a>
                </div>
            </div>
            <div class="hero-visual" aria-label="Sơ đồ luồng kết nối WebRTC P2P từ trình duyệt đến các thiết bị Linux" role="img">
                <div class="visual-topline"><span class="visual-mark"><i aria-hidden="true"></i> MẠNG THIẾT BỊ</span><span>LUỒNG KẾT NỐI P2P</span></div>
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
                <div class="visual-footer"><span class="visual-symbol" aria-hidden="true">⌁</span><span><strong>Phiên làm việc bảo mật</strong><small>Trình duyệt · WebRTC P2P · Linux Agent</small></span></div>
            </div>
            <a class="scroll-cue" href="#story" aria-label="Cuộn xuống để khám phá 3D"><span>Cuộn xuống để lướt theo hành trình kết nối 3D</span><i aria-hidden="true"></i></a>
        </section>

        <!-- ── Scrollytelling 3D Theater: Hành trình tín hiệu Aitogy Connect ── -->
        <section class="story story-enhanced" id="story" data-step="0" aria-labelledby="story-title">
            <div class="story-shell">
                <div class="story-copy">
                    <header class="story-heading">
                        <p class="overline">HÀNH TRÌNH TÍN HIỆU · 04 GIAI ĐOẠN</p>
                        <h2 id="story-title">Kết nối thiết bị biên an toàn.<br><span>Từ vi mạch phần cứng tới web terminal.</span></h2>
                        <div class="story-stepper" aria-label="Các giai đoạn kết nối">
                            <button type="button" class="step-pill is-active" data-step-indicator="0"><b>01</b> Edge Node</button>
                            <button type="button" class="step-pill" data-step-indicator="1"><b>02</b> P2P Tunnel</button>
                            <button type="button" class="step-pill" data-step-indicator="2"><b>03</b> Relay Gateway</button>
                            <button type="button" class="step-pill" data-step-indicator="3"><b>04</b> Web Terminal</button>
                        </div>
                    </header>
                    <div class="story-chapters">
                        <article data-story-step="0">
                            <span class="chapter-number">01 / 04</span>
                            <div>
                                <p class="chapter-label">THIẾT BỊ BIÊN &amp; HARDWARE AGENT</p>
                                <h3>Raspberry Pi 5 &amp; Thiết bị Linux.</h3>
                                <p>Thiết bị biên chạy Aitogy Agent siêu nhẹ (&lt;15MB RAM). Tương tự Raspberry Pi Connect, agent tự động phát hiện mạng nội bộ, kết nối an toàn mà không cần mở bất kỳ port nào trên router hay thiết lập VPN phức tạp.</p>
                                <div class="chapter-telemetry">
                                    <div class="telemetry-chip"><span>Thông số phần cứng</span><strong>Raspberry Pi 5 · BCM2712</strong></div>
                                    <div class="telemetry-chip"><span>Tài nguyên tiêu thụ</span><strong class="text-lime">CPU 6% · RAM 184MB/4GB · 41.5°C</strong></div>
                                </div>
                            </div>
                        </article>
                        <article data-story-step="1">
                            <span class="chapter-number">02 / 04</span>
                            <div>
                                <p class="chapter-label">GIAO THỨC TRUYỀN DẪN P2P TRỰC TIẾP</p>
                                <h3>WebRTC DataChannel qua ICE/STUN.</h3>
                                <p>Thiết lập kênh truyền ngang hàng (P2P) trực tiếp giữa trình duyệt và thiết bị Linux. NAT traversal tự động xuyên qua mọi lớp firewall doanh nghiệp với độ trễ tối thiểu, bảo mật mã hóa đầu cuối DTLS-SRTP.</p>
                                <div class="chapter-telemetry">
                                    <div class="telemetry-chip"><span>Phương thức truyền dẫn</span><strong class="text-lime">WebRTC P2P Direct · Ports: 0</strong></div>
                                    <div class="telemetry-chip"><span>Độ trễ &amp; Băng thông</span><strong>RTT 14ms · DataChannel Active</strong></div>
                                </div>
                            </div>
                        </article>
                        <article data-story-step="2">
                            <span class="chapter-number">03 / 04</span>
                            <div>
                                <p class="chapter-label">HẠ TẦNG RELAY &amp; ĐIỀU PHỐI ĐỘC LẬP</p>
                                <h3>Sovereign Gateway &amp; Private COTURN.</h3>
                                <p>Khi gặp môi trường Symmetric NAT nghiêm ngặt hoặc mạng doanh nghiệp chặn UDP, luồng dữ liệu tự động chuyển hướng qua cụm COTURN Relay riêng biệt do doanh nghiệp tự chủ, đảm bảo khả năng kết nối 100% không gián đoạn.</p>
                                <div class="chapter-telemetry">
                                    <div class="telemetry-chip"><span>Hạ tầng Relay</span><strong>Private COTURN · TLS 1.3</strong></div>
                                    <div class="telemetry-chip"><span>Bảo mật tín hiệu</span><strong class="text-lime">Mã hóa đầu cuối · Zero Leak</strong></div>
                                </div>
                            </div>
                        </article>
                        <article data-story-step="3">
                            <span class="chapter-number">04 / 04</span>
                            <div>
                                <p class="chapter-label">PHIÊN LÀM VIỆC &amp; ĐIỀU KHIỂN TẬP TRUNG</p>
                                <h3>Interactive Web Terminal &amp; Fleet Dashboard.</h3>
                                <p>Mở phiên shell PTY tương tác đầy đủ trực tiếp trong trình duyệt, hỗ trợ phím tắt, htop, nano, tmux mượt mà như cắm cáp console trực tiếp vào bo mạch, song song giám sát tài nguyên toàn bộ fleet theo thời gian thực.</p>
                                <div class="chapter-telemetry">
                                    <div class="telemetry-chip"><span>Môi trường shell</span><strong class="text-lime">Bash v5.2 · root / admin</strong></div>
                                    <div class="telemetry-chip"><span>Khả năng điều khiển</span><strong>Full PTY · Fleet Telemetry Live</strong></div>
                                </div>
                            </div>
                        </article>
                    </div>
                </div>
                <div class="story-stage" data-pose="0">
                    <canvas id="story-canvas" class="story-canvas" aria-label="Mô hình 3D Digital Twin Aitogy Connect"></canvas>
                    <div class="stage-hud" aria-hidden="true">
                        <div class="hud-top">
                            <span>AITOGY CONNECT · 3D DIGITAL TWIN</span>
                            <span id="hud-camera-mode">CAM 01A · ZOOM CẬN CẢNH RASPBERRY PI 5</span>
                        </div>
                        <div class="story-progress"><span id="story-progress-bar"></span></div>
                        <div class="story-caption">
                            <div>
                                <span>HÀNH TRÌNH TÍN HIỆU</span>
                                <strong id="story-caption-text">Khởi tạo thiết bị biên · Agent &amp; SoC phần cứng</strong>
                            </div>
                            <span class="story-step-badge" id="story-step-badge">BƯỚC 01 / 04</span>
                        </div>
                    </div>
                    <div class="stage-callouts" id="stage-callouts" aria-hidden="true">
                        <div class="callout-pin is-active" data-pin="pi"><i></i><div><small>RASPBERRY PI 5</small><strong id="pin-pi-val">BCM2712 · 41.5°C</strong></div></div>
                        <div class="callout-pin" data-pin="tunnel"><i></i><div><small>P2P DATA CONDUIT</small><strong id="pin-tunnel-val">WebRTC · 14ms</strong></div></div>
                        <div class="callout-pin" data-pin="gateway"><i></i><div><small>DIN GATEWAY</small><strong id="pin-gw-val">COTURN · Relay</strong></div></div>
                        <div class="callout-pin" data-pin="terminal"><i></i><div><small>WEB TERMINAL</small><strong id="pin-term-val">Bash Shell · Live</strong></div></div>
                    </div>
                </div>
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
