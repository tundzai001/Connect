(() => {
    'use strict';

    const app = document.querySelector('#landing-app');
    if (!app) return;

    app.innerHTML = `
        <div class="landing-background" aria-hidden="true">
            <div class="landing-grid"></div>
            <div class="landing-orb landing-orb-cyan"></div>
            <div class="landing-orb landing-orb-blue"></div>
            <div class="landing-scanline"></div>
        </div>

        <header class="site-header" id="site-header">
            <div class="landing-container header-inner">
                <a class="landing-brand" href="/" aria-label="Aitogy Connect - Trang chủ">
                    <span class="landing-brand-mark" aria-hidden="true"></span>
                    <span class="landing-brand-copy"><strong>Aitogy</strong><small>Connect</small></span>
                </a>
                <nav class="desktop-nav" aria-label="Điều hướng chính">
                    <a href="#platform"><span>01</span>Nền tảng</a>
                    <a href="#how-it-works"><span>02</span>Cách hoạt động</a>
                    <a href="#architecture"><span>03</span>Kiến trúc</a>
                </nav>
                <div class="header-actions">
                    <a class="landing-button landing-button-ghost" href="/login?next=%2Fdashboard">Đăng nhập</a>
                    <a class="landing-button landing-button-primary" href="#architecture">Xem hệ thống <i class="bi bi-arrow-up-right" aria-hidden="true"></i></a>
                    <button class="menu-button" id="menu-toggle" type="button" aria-expanded="false" aria-controls="mobile-menu" aria-label="Mở trình đơn">
                        <i class="bi bi-list" aria-hidden="true"></i>
                    </button>
                </div>
            </div>
            <nav class="mobile-menu" id="mobile-menu" aria-label="Điều hướng di động" hidden>
                <a href="#platform">Nền tảng</a>
                <a href="#how-it-works">Cách hoạt động</a>
                <a href="#architecture">Kiến trúc</a>
                <a href="/login?next=%2Fdashboard">Đăng nhập bảng điều khiển</a>
            </nav>
        </header>

        <main class="landing-main" id="landing-main">
            <section class="hero" id="platform" aria-labelledby="hero-title">
                <div class="landing-container hero-grid">
                    <div class="hero-copy" data-hero-copy>
                        <p class="overline"><span class="live-dot"></span>Aitogy Connect / Điều khiển edge riêng tư</p>
                        <h1 id="hero-title">Điều khiển Linux <em>từ mọi nơi.</em></h1>
                        <p class="hero-lead">Một hệ thống điều khiển tự chủ cho toàn bộ thiết bị Linux của bạn. Kết nối trực tiếp khi có thể, chuyển sang relay hoặc đường dự phòng khi cần.</p>
                        <div class="hero-actions">
                            <a class="landing-button landing-button-primary" href="/login?next=%2Fdashboard">Mở bảng điều khiển <i class="bi bi-arrow-right" aria-hidden="true"></i></a>
                            <a class="landing-button landing-button-ghost" href="#how-it-works">Tìm hiểu cách hoạt động</a>
                        </div>
                        <div class="hero-proof" aria-label="Các khả năng chính">
                            <span><i class="bi bi-check2-circle" aria-hidden="true"></i>WebRTC trực tiếp</span><i aria-hidden="true"></i>
                            <span><i class="bi bi-check2-circle" aria-hidden="true"></i>TURN relay</span><i aria-hidden="true"></i>
                            <span><i class="bi bi-check2-circle" aria-hidden="true"></i>WSS dự phòng</span>
                        </div>
                    </div>

                    <div class="hero-visual" role="img" aria-label="Sơ đồ kết nối giữa trình duyệt, hệ thống điều khiển và thiết bị Linux" data-hero-visual>
                        <div class="visual-header"><span>AITOGY / MẠNG EDGE</span><span class="visual-live"><i class="bi bi-circle-fill" aria-hidden="true"></i> ĐƯỜNG TRUYỀN TRỰC TIẾP</span></div>
                        <div class="visual-stage" aria-hidden="true">
                            <span class="visual-path visual-path-one"></span><span class="visual-path visual-path-two"></span>
                            <span class="visual-signal signal-one"></span><span class="visual-signal signal-two"></span>
                            <span class="visual-pill pill-top"><i></i>WEBRTC / TRỰC TIẾP</span>
                            <span class="visual-pill pill-left"><i></i>MQTT / ĐIỀU KHIỂN</span>
                            <span class="visual-pill pill-right"><i></i>TURN / RELAY</span>
                            <div class="visual-node"><i class="bi bi-cpu" aria-hidden="true"></i><small>LINUX AGENT</small></div>
                        </div>
                        <div class="visual-footer"><span>ĐƯỜNG TRUYỀN RIÊNG TƯ</span><span>KHÔNG CẦN MỞ CỔNG PUBLIC</span></div>
                    </div>
                </div>
            </section>

            <section class="landing-container proof-strip" aria-label="Các lớp truyền tải" data-reveal>
                <article class="proof-card"><span>01 / Chính</span><strong>MQTT</strong><p>Heartbeat, thông tin thiết bị và lệnh bất đồng bộ.</p></article>
                <article class="proof-card"><span>02 / Phiên</span><strong>WebRTC</strong><p>Phiên shell đi trực tiếp giữa trình duyệt và agent.</p></article>
                <article class="proof-card"><span>03 / Trung chuyển</span><strong>TURN</strong><p>Đường trung chuyển an toàn khi hai đầu không thể kết nối trực tiếp.</p></article>
                <article class="proof-card"><span>04 / Dự phòng</span><strong>WSS</strong><p>Đường dự phòng cho control khi MQTT gặp sự cố.</p></article>
            </section>

            <section class="landing-section" id="how-it-works" aria-labelledby="features-title">
                <div class="landing-container">
                    <div class="section-heading" data-reveal>
                        <p class="overline">Một hệ thống · Ba lớp bảo vệ</p>
                        <h2 id="features-title">Tự chủ hạ tầng.<br><em>Luôn giữ được đường điều khiển.</em></h2>
                        <p>Thiết bị không cần mở cổng công khai. Người dùng chỉ cần truy cập bảng điều khiển; lớp truyền tải được điều phối ở phía sau.</p>
                    </div>
                    <div class="feature-grid">
                        <article class="feature-card" data-reveal><span class="feature-index">01</span><div class="feature-icon"><i class="bi bi-diagram-3" aria-hidden="true"></i></div><h3>Kết nối trực tiếp</h3><p>WebRTC ưu tiên đường đi ngắn nhất để phiên tương tác nhanh và giảm phụ thuộc vào máy chủ trung gian.</p></article>
                        <article class="feature-card" data-reveal><span class="feature-index">02</span><div class="feature-icon"><i class="bi bi-shield-check" aria-hidden="true"></i></div><h3>Trung chuyển có kiểm soát</h3><p>TURN chỉ được dùng khi cần thiết, giữ lưu lượng trong hạ tầng do bạn kiểm soát và quan sát được.</p></article>
                        <article class="feature-card" data-reveal><span class="feature-index">03</span><div class="feature-icon"><i class="bi bi-arrow-repeat" aria-hidden="true"></i></div><h3>Đường dự phòng rõ ràng</h3><p>Khi MQTT mất kết nối, agent vẫn hoạt động; WebSocket tiếp tục nhận lệnh và báo trạng thái.</p></article>
                    </div>
                </div>
            </section>

            <section class="landing-section" id="architecture" aria-labelledby="architecture-title">
                <div class="landing-container architecture">
                    <div class="architecture-panel" data-reveal role="img" aria-label="Luồng dữ liệu từ người dùng qua hai server đến Linux agent">
                        <span class="architecture-label">Sơ đồ truyền tải / đường được kiểm soát</span>
                        <div class="architecture-flow" aria-hidden="true">
                            <div class="flow-node"><i class="bi bi-window-stack" aria-hidden="true"></i><div><strong>Trình duyệt</strong><small>connect.aitogy.com</small></div><span class="flow-state">NGƯỜI DÙNG</span></div>
                            <div class="flow-line"></div>
                            <div class="flow-node"><i class="bi bi-hdd-network" aria-hidden="true"></i><div><strong>Hệ thống điều khiển Aitogy</strong><small>API + signaling + WSS</small></div><span class="flow-state">TRỰC TUYẾN</span></div>
                            <div class="flow-line"></div>
                            <div class="flow-node"><i class="bi bi-router" aria-hidden="true"></i><div><strong>Nút truyền tải</strong><small>MQTT + TURN relay</small></div><span class="flow-state">RIÊNG TƯ</span></div>
                            <div class="flow-line"></div>
                            <div class="flow-node"><i class="bi bi-terminal" aria-hidden="true"></i><div><strong>Linux agent</strong><small>Lệnh + dữ liệu giám sát</small></div><span class="flow-state">SẴN SÀNG</span></div>
                        </div>
                    </div>
                    <div class="architecture-copy" data-reveal>
                        <p class="overline">Kiến trúc tách vai trò</p>
                        <h2>Web là nơi bạn làm việc.<br><em>Lớp truyền tải là nơi hệ thống kết nối.</em></h2>
                        <p>Hệ thống điều khiển trên Aitogy Connect phục vụ người dùng và quản lý fleet. MQTT, TURN và các đường dự phòng nằm ở lớp truyền tải riêng, giúp từng phần có thể vận hành và kiểm tra độc lập.</p>
                        <ul class="architecture-points">
                            <li><i class="bi bi-check2" aria-hidden="true"></i><span>Không cần mở cổng inbound trên thiết bị Linux.</span></li>
                            <li><i class="bi bi-check2" aria-hidden="true"></i><span>Một giao diện cho nhiều agent và nhiều phiên.</span></li>
                            <li><i class="bi bi-check2" aria-hidden="true"></i><span>Trạng thái kết nối luôn hiển thị đúng đường truyền đang dùng.</span></li>
                        </ul>
                    </div>
                </div>
            </section>

            <section class="landing-container landing-cta" data-reveal aria-labelledby="cta-title">
                <p class="overline">Sẵn sàng khi hệ thống của bạn sẵn sàng</p>
                <h2 id="cta-title">Bắt đầu từ một agent.<br><em>Mở rộng đến toàn bộ edge.</em></h2>
                <p>Đăng nhập vào bảng điều khiển để xem danh sách thiết bị và mở phiên điều khiển riêng tư.</p>
                <a class="landing-button landing-button-primary" href="/login?next=%2Fdashboard">Vào Aitogy Connect <i class="bi bi-arrow-right" aria-hidden="true"></i></a>
            </section>
        </main>

        <footer class="landing-container landing-footer">
            <span><strong>Aitogy</strong> Connect · Điều khiển Linux riêng tư</span>
            <span class="footer-meta"><a href="/login?next=%2Fdashboard">Bảng điều khiển</a> · © ${new Date().getFullYear()} Aitogy</span>
        </footer>
    `;

    const $ = (selector, root = document) => root.querySelector(selector);
    const header = $('#site-header');
    const menu = $('#mobile-menu');
    const menuToggle = $('#menu-toggle');
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    function closeMenu(restoreFocus = false) {
        if (!menu || menu.hidden) return;
        menu.hidden = true;
        menuToggle?.setAttribute('aria-expanded', 'false');
        menuToggle?.setAttribute('aria-label', 'Mở trình đơn');
        if (restoreFocus) menuToggle?.focus();
    }

    function openMenu() {
        if (!menu) return;
        menu.hidden = false;
        menuToggle?.setAttribute('aria-expanded', 'true');
        menuToggle?.setAttribute('aria-label', 'Đóng trình đơn');
        menu.querySelector('a')?.focus();
    }

    menuToggle?.addEventListener('click', () => (menu.hidden ? openMenu() : closeMenu()));
    menu?.addEventListener('click', (event) => { if (event.target.closest('a')) closeMenu(); });
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenu(true); });

    const syncHeader = () => header?.classList.toggle('scrolled', window.scrollY > 12);
    window.addEventListener('scroll', syncHeader, {passive: true});
    syncHeader();

    const revealItems = [...document.querySelectorAll('[data-reveal]')];
    if (reducedMotion || !('IntersectionObserver' in window)) {
        revealItems.forEach((item) => item.classList.add('is-visible'));
    } else {
        const observer = new IntersectionObserver((entries, instance) => {
            entries.filter((entry) => entry.isIntersecting).forEach((entry) => {
                entry.target.classList.add('is-visible');
                instance.unobserve(entry.target);
            });
        }, {rootMargin: '0px 0px -8%'});
        revealItems.forEach((item) => observer.observe(item));
    }

    if (!reducedMotion && window.gsap) {
        window.gsap.from('[data-hero-copy]', {y: 24, opacity: 0, duration: .45, ease: 'power3.out'});
        window.gsap.from('[data-hero-visual]', {x: 24, opacity: 0, duration: .5, delay: .08, ease: 'power3.out'});
    }
})();
