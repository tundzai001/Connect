const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-5-5 5 5-5 5"/></svg>';
const dashboard = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>';
const map = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Z M9 3v15M15 6v15"/></svg>';
const satellite = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.93 19.07A10 10 0 0 1 19.07 4.93M7.76 16.24a6 6 0 0 1 8.48-8.48m-5.65 5.65a2 2 0 1 1 2.82-2.82"/></svg>';
const wave = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12c2.5-4 5.5-4 8 0s5.5 4 8 0 5.5-4 8 0"/></svg>';
const shield = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>';
const cpu = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9h6v6H9zM9 1v3m6-3v3M9 20v3m6-3v3M20 9h3m-3 6h3M1 9h3m-3 6h3"/></svg>';

export function renderLandingTemplate(logoUrl = '/assets/aitogy.png') {
    return `
    <a class="skip-link" href="#main">Bỏ qua đến nội dung chính</a>
    <header class="site-header" id="site-header">
        <div class="header-inner">
            <a class="brand" href="/" aria-label="Aitogy Monitoring — Trang chủ">
                <span class="brand-plate"><img src="${logoUrl}" width="759" height="329" alt="Aitogy"></span>
                <span class="brand-rule" aria-hidden="true"></span>
                <span class="brand-product"><strong>Monitoring</strong><small>Quan trắc &amp; Điều khiển</small></span>
            </a>
            <nav class="desktop-nav" aria-label="Điều hướng chính">
                <a href="/" aria-current="page">Trang chủ</a>
                <a href="#solutions">Giải pháp</a>
                <a href="#network">Trạng thái mạng</a>
                <a href="#about">Về công ty</a>
                <a href="/about">Chi tiết</a>
                <a href="/dashboard">Dashboard</a>
            </nav>
            <div class="header-actions">
                <button class="theme-switch" id="theme-toggle" type="button" aria-label="Chuyển giao diện tối" aria-pressed="false">
                    <svg class="theme-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 15.6A8.6 8.6 0 0 1 8.4 3.8 8.6 8.6 0 1 0 20.2 15.6Z"/></svg>
                    <svg class="theme-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3.6"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
                </button>
                <a class="button button-ghost login-link" id="auth-link" href="/login?next=%2Fdashboard">Tài khoản</a>
                <a class="button button-primary header-cta" href="/dashboard">Mở Dashboard ${arrow}</a>
                <button class="menu-button" id="menu-toggle" type="button" aria-expanded="false" aria-controls="mobile-menu" aria-label="Mở trình đơn">
                    <span></span><span></span><span></span>
                </button>
            </div>
        </div>
        <nav class="mobile-menu" id="mobile-menu" aria-label="Điều hướng di động" hidden>
            <a href="/" aria-current="page">Trang chủ</a>
            <a href="#solutions">Giải pháp quan trắc</a>
            <a href="#network">Trạng thái mạng</a>
            <a href="#about">Về công ty Aitogy</a>
            <a href="/about">Hồ sơ kỹ thuật</a>
            <a href="/dashboard">Bảng điều khiển</a>
            <a id="mobile-auth-link" href="/login?next=%2Fdashboard">Đăng nhập tài khoản</a>
        </nav>
    </header>

    <main id="main">
        <section class="hero" aria-labelledby="hero-title">
            <div class="hero-copy">
                <p class="eyebrow">AITOGY .,JSC <span class="eyebrow-rule" aria-hidden="true"></span> HẠ TẦNG DỮ LIỆU &amp; QUAN TRẮC</p>
                <h1 id="hero-title">Hệ thống quan trắc.<br><span>Hiểu rõ từng biến động.</span></h1>
                <p class="hero-lead">Dữ liệu từ các trạm quan trắc đập, sườn dốc sạt lở và thiết bị điều khiển Linux được kết nối trên một bản đồ — để bạn nắm chắc tình trạng công trình và môi trường ngay khi cần.</p>
                <div class="hero-capabilities" aria-label="Lĩnh vực quan trắc">
                    <span>Đập &amp; hồ chứa</span>
                    <span>Cảnh báo sạt lở</span>
                    <span>GNSS RTK milimet</span>
                    <span>Áp lực &amp; mực nước</span>
                    <span>Điều khiển Edge Linux</span>
                </div>
            </div>

            <div class="hero-visual" aria-label="Sơ đồ hệ thống quan trắc đập và trạm cảnh báo sạt lở đất" role="img">
                <div class="visual-topline">
                    <span class="visual-mark"><i aria-hidden="true"></i> MẠNG QUAN TRẮC</span>
                    <span>SƠ ĐỒ HỆ THỐNG</span>
                </div>
                <svg class="terrain-art" viewBox="0 0 620 350" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                    <defs>
                        <pattern id="terrain-grid" width="34" height="34" patternUnits="userSpaceOnUse">
                            <path d="M34 0H0V34" stroke="#ffffff" stroke-opacity=".055" fill="none"/>
                        </pattern>
                        <linearGradient id="reservoir-fill" x1="0" y1="0" x2="1" y2="1">
                            <stop stop-color="#62b5ae" stop-opacity=".55"/>
                            <stop offset="1" stop-color="#183e4d" stop-opacity=".7"/>
                        </linearGradient>
                    </defs>
                    <rect width="620" height="350" fill="url(#terrain-grid)"/>
                    <g fill="none" stroke="#93b8ad" stroke-opacity=".23" stroke-width="1.25">
                        <path d="M-53 84C47 69 73 150 153 131c92-22 126-111 214-88 69 18 92 79 169 52 44-15 89-19 139-1"/>
                        <path d="M-39 116C48 107 83 182 160 161c89-24 129-110 216-86 66 18 95 72 165 47 56-20 96-13 139 5"/>
                        <path d="M-43 146C49 140 93 206 165 188c86-21 134-110 222-85 68 19 99 71 164 46 54-21 100-8 130 12"/>
                        <path d="M-45 180C44 169 96 236 175 213c90-26 138-107 224-82 62 18 93 74 159 47 51-21 91-10 122 6"/>
                        <path d="M-40 212C54 200 101 267 185 239c89-29 140-106 227-78 62 20 89 75 156 48 46-18 79-8 114 11"/>
                        <path d="M-42 245C53 230 115 299 197 267c92-36 141-106 230-76 62 21 90 78 159 48 38-16 69-3 96 11"/>
                        <path d="M-34 276C53 263 121 332 214 295c91-37 144-104 230-75 60 20 88 76 151 50 37-15 62-5 89 9"/>
                    </g>
                    <path d="M-10 292C65 246 115 297 181 257c68-42 127-78 196-60 82 21 94 97 164 65 47-21 69-22 89-16v104H-10Z" fill="url(#reservoir-fill)"/>
                    <path d="M-10 292C65 246 115 297 181 257c68-42 127-78 196-60 82 21 94 97 164 65 47-21 69-22 89-16" fill="none" stroke="#9ad6cc" stroke-width="2"/>
                    <path d="M224 233c52-17 93-15 132-5" stroke="#f4e2ac" stroke-width="7" stroke-linecap="round" fill="none"/>
                    <path d="M225 240c52-17 93-15 132-5" stroke="#d2aa68" stroke-width="2" fill="none"/>
                    <path d="M168 155 258 220M390 105 331 216M473 202 360 229" fill="none" stroke="#b9e6d6" stroke-opacity=".55" stroke-width="1.5" stroke-dasharray="4 6"/>
                    <g fill="#d4f1e7" stroke="#173c42" stroke-width="3">
                        <circle cx="166" cy="153" r="8"/>
                        <circle cx="391" cy="105" r="8"/>
                        <circle cx="475" cy="202" r="8"/>
                    </g>
                    <g fill="none" stroke="#d4f1e7" stroke-opacity=".42">
                        <circle cx="166" cy="153" r="17"/>
                        <circle cx="391" cy="105" r="17"/>
                        <circle cx="475" cy="202" r="17"/>
                    </g>
                </svg>
                <span class="visual-label label-water"><span class="label-dot" aria-hidden="true"></span>Mực nước &amp; Thấm</span>
                <span class="visual-label label-gnss"><span class="label-dot" aria-hidden="true"></span>GNSS RTK</span>
                <span class="visual-label label-rain"><span class="label-dot" aria-hidden="true"></span>Lượng mưa</span>
                <div class="visual-footer">
                    <span class="visual-symbol" aria-hidden="true">⌁</span>
                    <span><strong>Quan sát toàn cảnh</strong><small>Trạm · Cảm biến · Dữ liệu</small></span>
                </div>
            </div>
        </section>

        <section class="access-section" aria-labelledby="access-title">
            <div class="section-heading">
                <h2 id="access-title">Truy cập nhanh</h2>
                <span>Chọn không gian làm việc</span>
            </div>
            <div class="access-grid">
                <a class="access-card access-map" href="/dashboard">
                    <div class="card-heading">
                        <span class="access-icon">${map}</span>
                        <span class="destination">Giám sát trực tuyến</span>
                        <span class="card-arrow">${arrow}</span>
                    </div>
                    <h3>Bản đồ quan trắc &amp; Thiết bị</h3>
                    <p>Xem vị trí và trạng thái các điểm quan trắc. Tra cứu dữ liệu chuyển vị và cảm biến theo từng khu vực công trình.</p>
                    <div class="card-bottom">
                        <span>Vị trí · Trạng thái · Cảm biến</span>
                        <strong>Mở không gian giám sát ${arrow}</strong>
                    </div>
                </a>

                <a class="access-card access-management" href="/management">
                    <div class="card-heading">
                        <span class="access-icon">${dashboard}</span>
                        <span class="destination">Quản lý &amp; Vận hành</span>
                        <span class="card-arrow">${arrow}</span>
                    </div>
                    <h3>Dashboard</h3>
                    <p>Quản lý dự án, trạm quan trắc và fleet thiết bị Linux. Cấu hình cảnh báo, người dùng và xuất báo cáo tự động.</p>
                    <div class="card-bottom">
                        <span>Dự án · Fleet Linux · Báo cáo</span>
                        <strong>Mở Dashboard ${arrow}</strong>
                    </div>
                </a>
            </div>
        </section>

        <section class="network-section" id="network" aria-labelledby="network-title">
            <div class="section-heading">
                <h2 id="network-title">Trạng thái mạng quan trắc</h2>
                <div class="updated" id="metrics-status" role="status" aria-live="polite">
                    <span class="status-dot" aria-hidden="true"></span>
                    <span>Đang tải trạng thái mạng…</span>
                    <button type="button" id="metrics-retry" hidden>Thử lại</button>
                </div>
            </div>
            <div class="metric-grid" id="metric-grid" aria-busy="true">
                <article class="metric-card">
                    <span>Tổng số trạm / thiết bị</span>
                    <strong id="stations-total">—</strong>
                    <p>trạm trong hệ thống</p>
                </article>
                <article class="metric-card">
                    <span><i class="dot online" aria-hidden="true"></i>Trực tuyến</span>
                    <strong id="stations-online">—</strong>
                    <p>đang gửi dữ liệu</p>
                </article>
                <article class="metric-card">
                    <span><i class="dot stale" aria-hidden="true"></i>Dữ liệu chậm</span>
                    <strong id="stations-stale">—</strong>
                    <p>cần kiểm tra kết nối</p>
                </article>
                <article class="metric-card">
                    <span><i class="dot offline" aria-hidden="true"></i>Ngoại tuyến</span>
                    <strong id="stations-offline">—</strong>
                    <p>chưa có tín hiệu</p>
                </article>
            </div>
        </section>

        <section class="solutions-section" id="solutions" aria-labelledby="solutions-title">
            <div class="section-heading">
                <h2 id="solutions-title">Giải pháp kỹ thuật chuyên sâu</h2>
                <span>Công nghệ từ Aitogy</span>
            </div>
            <div class="solutions-grid">
                <article class="solution-card">
                    <div class="solution-header">
                        <div class="solution-icon">${satellite}</div>
                        <span class="solution-badge">GNSS RTK ĐỘ CHÍNH XÁC CAO</span>
                    </div>
                    <h3>Đo chuyển vị vệ tinh độ chính xác milimet</h3>
                    <p>Trạm đo GNSS RTK tự động thu nhận tín hiệu đa hệ vệ tinh (GPS, GLONASS, BeiDou, Galileo), xử lý số liệu bình sai liên tục 24/7 để phát hiện các biến dạng dịch chuyển sườn dốc và thân đập với độ chính xác mm.</p>
                    <div class="solution-tags">
                        <span>Độ chính xác ±2mm</span>
                        <span>Bình sai tự động</span>
                        <span>Vector chuyển vị 3D</span>
                    </div>
                </article>

                <article class="solution-card">
                    <div class="solution-header">
                        <div class="solution-icon">${wave}</div>
                        <span class="solution-badge">QUAN TRẮC ĐẬP &amp; HỒ CHỨA</span>
                    </div>
                    <h3>Giám sát thấm, mực nước &amp; an toàn đập</h3>
                    <p>Thu thập và phân tích liên tục các chỉ số an toàn đập: áp lực nước kẽ rỗng (piezometer ngầm), mực nước thượng/hạ lưu, lưu lượng thấm, ứng suất nhiệt khối bê tông và chuyển vị khe co giãn theo quy chuẩn kỹ thuật.</p>
                    <div class="solution-tags">
                        <span>Áp lực thấm (kPa)</span>
                        <span>Mực nước tự động</span>
                        <span>Cảm biến dây rung</span>
                    </div>
                </article>

                <article class="solution-card">
                    <div class="solution-header">
                        <div class="solution-icon">${shield}</div>
                        <span class="solution-badge">CẢNH BÁO SỚM THIÊN TAI</span>
                    </div>
                    <h3>Cảnh báo sớm sạt lở &amp; trượt dốc</h3>
                    <p>Tích hợp cảm biến đo nghiêng đa trục MEMS (tiltmeter), cảm biến đo dịch chuyển vết nứt (crackmeter) và trạm đo mưa tự động. Hệ thống tự động so sánh ngưỡng cảnh báo đa cấp và gửi cảnh báo kịp thời.</p>
                    <div class="solution-tags">
                        <span>Góc nghiêng ±0.01°</span>
                        <span>Đo mưa tự động</span>
                        <span>Ngưỡng đa cấp</span>
                    </div>
                </article>

                <article class="solution-card">
                    <div class="solution-header">
                        <div class="solution-icon">${cpu}</div>
                        <span class="solution-badge">EDGE LINUX &amp; IOT TỰ CHỦ</span>
                    </div>
                    <h3>Hạ tầng Gateway độc lập &amp; bảo mật</h3>
                    <p>Linux Gateway tự chủ tại hiện trường hỗ trợ đa giao thức (Modbus RS485, SDI-12, 4-20mA, LoRa). Truyền thông P2P qua WebRTC trực tiếp, dự phòng MQTT và WSS, không phụ thuộc máy chủ ngoại lai.</p>
                    <div class="solution-tags">
                        <span>WebRTC P2P</span>
                        <span>MQTT Control</span>
                        <span>Không cần mở port</span>
                    </div>
                </article>
            </div>
        </section>

        <section class="company-section" id="about" aria-labelledby="company-title">
            <div class="section-heading">
                <h2 id="company-title">Về công ty AITOGY</h2>
                <span>Đơn vị chủ quản &amp; phát triển</span>
            </div>
            <div class="company-card">
                <div class="company-main">
                    <h3>Công ty Cổ phần Công nghệ Hạ tầng Aitogy</h3>
                    <p class="company-legal">AITOGY INFRASTRUCTURE TECHNOLOGY JOINT STOCK COMPANY (AITOGY .,JSC)</p>
                    <p class="company-desc">Aitogy là doanh nghiệp tiên phong tại Việt Nam trong lĩnh vực nghiên cứu, tích hợp và triển khai hệ thống giải pháp công nghệ cao cho quan trắc an toàn công trình, đập thủy điện, hồ chứa thủy lợi và cảnh báo sớm thiên tai trượt lở đất đá.</p>
                    <div class="company-highlights">
                        <div class="company-highlight">
                            <strong>Làm chủ công nghệ</strong>
                            <small>Tự chủ thiết kế phần cứng IoT hiện trường và nền tảng phần mềm</small>
                        </div>
                        <div class="company-highlight">
                            <strong>Chuẩn kỹ thuật quốc tế</strong>
                            <small>Tương thích cảm biến địa kỹ thuật hàng đầu thế giới</small>
                        </div>
                        <div class="company-highlight">
                            <strong>Triển khai thực tế</strong>
                            <small>Đã ứng dụng tại các công trình đập và điểm xung yếu toàn quốc</small>
                        </div>
                        <div class="company-highlight">
                            <strong>Hỗ trợ kỹ thuật 24/7</strong>
                            <small>Đội ngũ chuyên gia trắc địa, địa kỹ thuật và IoT giàu kinh nghiệm</small>
                        </div>
                    </div>
                </div>
                <div class="company-info-panel">
                    <div>
                        <h4>Thông tin liên hệ &amp; Pháp lý</h4>
                        <address class="info-list">
                            <div class="info-item">
                                <span class="info-label">Trụ sở</span>
                                <span class="info-val">Số 16B Ngõ 187 phố Mai Dịch, Phường Phú Diễn, Quận Bắc Từ Liêm, Hà Nội</span>
                            </div>
                            <div class="info-item">
                                <span class="info-label">Hotline</span>
                                <span class="info-val"><a href="tel:+84912844919">+84 912 844 919</a></span>
                            </div>
                            <div class="info-item">
                                <span class="info-label">Email</span>
                                <span class="info-val"><a href="mailto:aitogyaitogy@gmail.com">aitogyaitogy@gmail.com</a></span>
                            </div>
                            <div class="info-item">
                                <span class="info-label">Website</span>
                                <span class="info-val"><a href="https://aitogy.click">aitogy.click</a> · <a href="https://monitoring.aitogy.com">monitoring.aitogy.com</a></span>
                            </div>
                        </address>
                    </div>
                    <div class="company-actions">
                        <a class="button button-secondary" href="/about">Xem trang giới thiệu chi tiết ${arrow}</a>
                    </div>
                </div>
            </div>
        </section>

        <section class="about-link" aria-labelledby="cta-bottom-title">
            <div>
                <h2 id="cta-bottom-title">Bắt đầu theo dõi với Aitogy Monitoring</h2>
                <p>Khám phá toàn bộ danh mục cảm biến, quy trình thu thập và nền tảng quản trị dữ liệu.</p>
            </div>
            <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                <a class="button button-ghost" href="/about">Tìm hiểu thêm ${arrow}</a>
                <a class="button button-primary" href="/dashboard">Mở Dashboard ${arrow}</a>
            </div>
        </section>
    </main>

    <footer class="site-footer">
        <div class="footer-inner">
            <div>
                <strong>AITOGY .,JSC — CÔNG NGHỆ HẠ TẦNG &amp; QUAN TRẮC</strong>
                <p>Nền tảng quan trắc đập, công trình, cảnh báo sạt lở và điều khiển Linux an toàn.</p>
            </div>
            <address class="footer-contact" aria-label="Thông tin liên hệ Aitogy">
                <a href="tel:+84912844919">+84 912 844 919</a>
                <a href="mailto:aitogyaitogy@gmail.com">aitogyaitogy@gmail.com</a>
                <a href="https://www.facebook.com/profile.php?id=100062949955358" target="_blank" rel="noopener noreferrer">Facebook</a>
            </address>
            <span class="copyright">© 2026 AITOGY .,JSC. Bảo lưu mọi quyền.</span>
        </div>
    </footer>
    `;
}
