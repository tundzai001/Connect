import { MobileBasePage } from './mobile-base-view.js';
import { AddUserDialog, EditUserDialog, UsersPage } from './users-view.js';

const h = React.createElement;

const icon = (name) => h('i', {className: `bi bi-${name}`, 'aria-hidden': 'true'});
const closeButton = (id, label = 'Đóng') => h('button', {
    className: 'dialog-close', type: 'button', 'data-close-dialog': id, 'aria-label': label,
}, icon('x-lg'));
const option = (value, label) => h('option', {value}, label);
const field = (label, control, hint = '') => h('label', {className: 'form-field'}, h('span', null, label), control, hint && h('small', {className: 'field-help'}, hint));

const themeSwitchButton = () => h('button', {
    className: 'icon-button theme-switch',
    id: 'theme-toggle',
    type: 'button',
    'aria-label': 'Chuyển giao diện sáng/tối',
    'aria-pressed': 'false',
    title: 'Chuyển đổi giao diện Sáng / Tối',
},
    h('svg', {className: 'theme-moon', viewBox: '0 0 24 24', 'aria-hidden': 'true'},
        h('path', {d: 'M20.2 15.6A8.6 8.6 0 0 1 8.4 3.8 8.6 8.6 0 1 0 20.2 15.6Z'})
    ),
    h('svg', {className: 'theme-sun', viewBox: '0 0 24 24', 'aria-hidden': 'true'},
        h('circle', {cx: '12', cy: '12', r: '3.6'}),
        h('path', {d: 'M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'})
    ),
);

function Header() {
    const pathname = location.pathname;
    const isOverview = pathname === '/dashboard' || pathname === '/';
    const isDevices = pathname === '/devices';
    const isManagement = pathname === '/management';
    const nav = [
        ['/dashboard', 'grid-1x2', 'Dashboard', isOverview],
        ['/devices', 'hdd-stack', 'Thiết bị', isDevices],
        ['/mobile-base', 'usb-symbol', 'Base di động', pathname === '/mobile-base'],
        ['/management', 'sliders', 'Quản trị', isManagement],
    ];
    return h('header', {className: 'connect-header'}, h('div', {className: 'dashboard-container header-main'},
        h('a', {className: 'connect-brand', href: '/', 'aria-label': 'Aitogy Connect — Trang chủ'},
            h('span', {className: 'brand-plate', style: {width: '76px', display: 'block', flex: '0 0 auto'}},
                h('img', {src: '/assets/aitogy.png', width: '759', height: '329', alt: 'Aitogy', style: {width: '100%', height: 'auto', display: 'block'}})
            ),
            h('span', {className: 'connect-brand-name', style: {marginLeft: '10px'}},
                h('strong', null, 'Aitogy'),
                h('small', null, 'Connect')
            ),
        ),
        h('nav', {className: 'dashboard-nav', 'aria-label': 'Điều hướng chính'},
            ...nav.map(([href, glyph, label, active]) => h('a', {
                className: `nav-button${active ? ' is-active' : ''}`, href,
                'aria-label': label, 'aria-current': active ? 'page' : undefined,
                'data-nav-href': href,
            }, icon(glyph), h('span', null, label))),
        ),
        h('div', {className: 'header-tools'},
            themeSwitchButton(),
            h('div', {className: 'header-health'},
                h('span', {className: 'status-dot', id: 'controlDot'}),
                h('i', {className: 'control-icon bi bi-arrow-repeat', id: 'controlIcon', 'aria-hidden': 'true'}),
                h('span', {id: 'controlStatus'}, 'Đang kiểm tra MQTT')
            ),
            h('div', {className: 'account-controls'},
                h('span', {className: 'account-email', id: 'accountEmail'}, 'Đang tải tài khoản…'),
                h('span', {className: 'avatar-button', id: 'avatarInitial'}, 'A'),
                h('button', {className: 'logout-button', id: 'logoutButton', type: 'button'}, 'Đăng xuất'),
            ),
        ),
    ));
}

function Heading({kicker, title, description, actions = []}) {
    return h('div', {className: 'page-heading'},
        h('div', null, h('p', {className: 'page-kicker'}, kicker), h('h1', null, title), description && h('p', {className: 'page-description'}, description)),
        h('div', {className: 'page-actions'}, ...actions),
    );
}

function DashboardOverviewPage({hidden = false}) {
    return h('section', {className: `dashboard-view overview-page${hidden ? '' : ' is-active'}`, 'data-view-panel': 'overview', hidden},
        h(Heading, {
            kicker: 'Tổng quan hệ thống', title: 'Fleet Dashboard',
            description: 'Giám sát phân bổ tài nguyên, tải CPU/RAM/SoC, trạng thái kết nối WebRTC & telemetry toàn bộ thiết bị Linux.',
            actions: [
                h('span', {className: 'sync-label', id: 'overviewLastUpdated'}, 'Chưa đồng bộ'),
                h('button', {className: 'refresh-button', id: 'overviewRefreshButton', type: 'button'}, icon('arrow-clockwise'), 'Làm mới'),
                h('button', {className: 'primary-button compact-button', id: 'overviewPairingBtn', type: 'button'}, icon('plus'), 'Thiết lập Pi / Linux'),
            ],
        }),
        h('div', {className: 'fleet-metrics', 'aria-label': 'Tổng quan số lượng fleet'},
            h('article', {className: 'metric-card metric-card-total'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Tổng số thiết bị'), icon('hdd-stack')),
                h('strong', {className: 'metric-value', id: 'metricTotal'}, '—'),
                h('span', {className: 'metric-note'}, 'agent Linux đã kích hoạt'),
            ),
            h('article', {className: 'metric-card metric-card-online'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Đang online'), h('span', {className: 'metric-status-dot'})),
                h('strong', {className: 'metric-value', id: 'metricOnline'}, '—'),
                h('span', {className: 'metric-note'}, 'heartbeat phản hồi định kỳ'),
            ),
            h('article', {className: 'metric-card metric-card-version'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Cần cập nhật'), icon('arrow-repeat')),
                h('strong', {className: 'metric-value', id: 'metricMismatch'}, '—'),
                h('span', {className: 'metric-note'}, 'agent lệch phiên bản'),
            ),
            h('article', {className: 'metric-card metric-card-control'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Control plane'), icon('activity')),
                h('strong', {className: 'metric-value metric-value-text', id: 'metricControl'}, 'Đang kiểm tra'),
                h('span', {className: 'metric-note'}, 'dịch vụ điều khiển · DB + MQTT'),
            ),
        ),
        h('div', {className: 'overview-grid'},
            h('article', {className: 'overview-card'},
                h('div', {className: 'card-heading'},
                    h('div', null,
                        h('p', {className: 'dialog-kicker'}, 'Tải hệ thống'),
                        h('h2', null, 'Tài nguyên trung bình Fleet'),
                    ),
                    h('span', {className: 'badge-pill', id: 'ovFleetSampleCount'}, '0 online'),
                ),
                h('div', {className: 'overview-card-body'},
                    h('div', {className: 'resource-meter-grid'},
                        h('div', {className: 'resource-meter-item'},
                            h('div', {className: 'meter-header'},
                                h('span', null, 'CPU Load'),
                                h('strong', {id: 'ovAvgCpu'}, '—%'),
                            ),
                            h('div', {className: 'meter-bar-track'},
                                h('div', {className: 'meter-bar-fill', id: 'ovAvgCpuBar', style: {width: '0%'}}),
                            ),
                            h('small', null, 'Trung bình tải CPU toàn fleet'),
                        ),
                        h('div', {className: 'resource-meter-item'},
                            h('div', {className: 'meter-header'},
                                h('span', null, 'RAM Usage'),
                                h('strong', {id: 'ovAvgRam'}, '—%'),
                            ),
                            h('div', {className: 'meter-bar-track'},
                                h('div', {className: 'meter-bar-fill meter-bar-fill-teal', id: 'ovAvgRamBar', style: {width: '0%'}}),
                            ),
                            h('small', null, 'Bộ nhớ RAM đã sử dụng'),
                        ),
                        h('div', {className: 'resource-meter-item'},
                            h('div', {className: 'meter-header'},
                                h('span', null, 'Nhiệt độ SoC'),
                                h('strong', {id: 'ovAvgTemp'}, '—°C'),
                            ),
                            h('div', {className: 'meter-bar-track'},
                                h('div', {className: 'meter-bar-fill meter-bar-fill-amber', id: 'ovAvgTempBar', style: {width: '0%'}}),
                            ),
                            h('small', null, 'Nhiệt độ chip / SoC trung bình'),
                        ),
                        h('div', {className: 'resource-meter-item'},
                            h('div', {className: 'meter-header'},
                                h('span', null, 'Lưu trữ đĩa'),
                                h('strong', {id: 'ovAvgDisk'}, '—%'),
                            ),
                            h('div', {className: 'meter-bar-track'},
                                h('div', {className: 'meter-bar-fill', id: 'ovAvgDiskBar', style: {width: '0%'}}),
                            ),
                            h('small', null, 'Dung lượng ổ rootfs đã dùng'),
                        ),
                    ),
                ),
            ),
            h('article', {className: 'overview-card'},
                h('div', {className: 'card-heading'},
                    h('div', null,
                        h('p', {className: 'dialog-kicker'}, 'Hạ tầng kết nối'),
                        h('h2', null, 'Trạng thái kênh truyền'),
                    ),
                    h('span', {className: 'status-dot online', title: 'Hệ thống vận hành bình thường'}),
                ),
                h('div', {className: 'overview-card-body'},
                    h('div', {className: 'transport-status-list'},
                        h('div', {className: 'transport-item'},
                            h('div', {className: 'transport-icon is-ok'}, icon('broadcast-pin')),
                            h('div', {className: 'transport-info'},
                                h('strong', null, 'Control Plane & MQTT Broker'),
                                h('span', null, 'Máy chủ điều phối tín hiệu điều khiển và heartbeat thời gian thực'),
                            ),
                            h('span', {className: 'transport-badge is-ok', id: 'ovMqttStatusBadge'}, 'Hoạt động'),
                        ),
                        h('div', {className: 'transport-item'},
                            h('div', {className: 'transport-icon is-ok'}, icon('arrow-left-right')),
                            h('div', {className: 'transport-info'},
                                h('strong', null, 'WebRTC P2P DataChannel'),
                                h('span', null, 'Truy cập terminal trực tiếp giữa browser và Linux agent (độ trễ thấp)'),
                            ),
                            h('span', {className: 'transport-badge is-ok'}, 'Sẵn sàng'),
                        ),
                        h('div', {className: 'transport-item'},
                            h('div', {className: 'transport-icon is-ok'}, icon('shield-check')),
                            h('div', {className: 'transport-info'},
                                h('strong', null, 'COTURN STUN / TURN Relay'),
                                h('span', null, 'Cầu nối dự phòng thông qua mã hóa khi thiết bị nằm sau NAT đối xứng'),
                            ),
                            h('span', {className: 'transport-badge is-ok'}, 'Khả dụng'),
                        ),
                    ),
                ),
            ),
        ),
        h('div', {className: 'quick-actions-banner'},
            h('div', {className: 'quick-card'},
                icon('hdd-stack'),
                h('div', null,
                    h('h3', null, 'Quản lý thiết bị'),
                    h('p', null, 'Xem danh sách chi tiết, tìm kiếm, gán nhãn và mở WebRTC shell cho từng máy.'),
                ),
                h('a', {className: 'secondary-button', href: '/devices', 'data-nav-href': '/devices'}, 'Mở danh sách thiết bị', icon('arrow-right')),
            ),
            h('div', {className: 'quick-card'},
                icon('plus-circle'),
                h('div', null,
                    h('h3', null, 'Thiết lập Pi / Linux'),
                    h('p', {id: 'pendingPiSummary', role: 'status'}, 'Đang tìm agent…'),
                ),
                h('button', {className: 'primary-button', id: 'overviewAddAgentBtn', type: 'button'}, 'Xem thiết bị chờ', icon('arrow-right')),
            ),
            h('div', {className: 'quick-card'},
                icon('diagram-3'),
                h('div', null,
                    h('h3', null, 'Dự án & Phân quyền'),
                    h('p', null, 'Tổ chức phân chia cụm thiết bị theo dự án và mời thành viên quản trị.'),
                ),
                h('a', {className: 'secondary-button', href: '/management', 'data-nav-href': '/management'}, 'Trung tâm quản trị', icon('arrow-right')),
            ),
        ),
        h('article', {className: 'overview-card', id: 'pendingPiCard', tabIndex: -1},
            h('div', {className: 'card-heading'}, h('h2', null, 'Pi / Linux chưa thiết lập')),
            h('div', {className: 'monitoring-grid overview-card-body', id: 'pendingPiList'}, h('p', null, 'Đang tải danh sách agent…')),
        ),
        h('article', {className: 'overview-card recent-devices-card'},
            h('div', {className: 'card-heading'},
                h('div', null,
                    h('p', {className: 'dialog-kicker'}, 'Hoạt động gần đây'),
                    h('h2', null, 'Thiết bị vừa gửi tín hiệu'),
                ),
                h('a', {className: 'view-all-link', href: '/devices', 'data-nav-href': '/devices'}, 'Xem tất cả', icon('arrow-right')),
            ),
            h('div', {className: 'table-scroll'},
                h('table', {className: 'device-table overview-table'},
                    h('thead', null, h('tr', null,
                        h('th', {scope: 'col'}, 'Thiết bị'),
                        h('th', {scope: 'col'}, 'Hệ điều hành / Model'),
                        h('th', {scope: 'col'}, 'Trạng thái'),
                        h('th', {scope: 'col'}, 'Lần cuối hoạt động'),
                        h('th', {scope: 'col', className: 'action-column'}, 'Truy cập nhanh'),
                    )),
                    h('tbody', {id: 'overviewRecentList'},
                        h('tr', null, h('td', {className: 'table-message', colSpan: 5}, 'Đang tải dữ liệu fleet…'))
                    ),
                ),
            ),
        ),
    );
}

function DeviceTable({children, monitoring = false}) {
    const columns = ['Thiết bị', 'Phiên bản', 'Phần cứng', 'Sức khỏe', 'Trạng thái'];
    return h('div', {className: 'device-table-card', id: monitoring ? 'monitoringDeviceTable' : undefined, hidden: monitoring},
        children,
        h('div', {className: 'table-scroll'}, h('table', {className: 'device-table'},
            h('caption', {className: 'sr-only'}, monitoring ? 'Thiết bị trong dự án' : 'Danh sách thiết bị đã đăng ký'),
            h('thead', null, h('tr', null, ...columns.map((label) => h('th', {scope: 'col'}, label)), h('th', {scope: 'col', className: 'action-column'}, 'Thao tác'))),
            h('tbody', {id: monitoring ? 'monitoringDeviceList' : 'deviceList'}, !monitoring && h('tr', null, h('td', {className: 'table-message', colSpan: 6}, h('span', {className: 'loading-spinner', 'aria-hidden': true}), 'Đang tải thiết bị…'))),
        )),
        !monitoring && h('div', {className: 'table-footer'}, h('span', {id: 'pageSummary'}, 'Đang tải danh sách thiết bị'), h('nav', {className: 'pagination', id: 'pagination', 'aria-label': 'Phân trang thiết bị'})),
    );
}

function DevicesPage({hidden = false}) {
    const monitoring = ['monitoring', 'rover_monitoring'].includes(new URLSearchParams(location.search).get('type'));
    return h('section', {className: `dashboard-view devices-page${hidden ? '' : ' is-active'}`, 'data-view-panel': 'devices', hidden},
        h(Heading, {
            kicker: h(React.Fragment, null, icon('broadcast'), monitoring ? 'Quan trắc theo dự án' : 'Mạng lưới GNSS'), title: monitoring ? 'Monitoring' : 'Base GNSS',
            actions: [
                h('span', {className: 'sync-label', id: 'lastUpdated'}, 'Chưa đồng bộ'),
                h('span', {className: 'auto-sync-label', id: 'autoSyncLabel'}, icon('arrow-repeat'), 'Tự động đồng bộ'),
            ],
        }),
        h('div', {className: 'device-toolbar'},
            h('div', {className: 'device-type-tabs', role: 'group', 'aria-label': 'Nhóm thiết bị'},
                h('button', {className: `device-type-tab${monitoring ? '' : ' is-active'}`, type: 'button', 'data-device-type': 'fixed_base', 'aria-pressed': monitoring ? 'false' : 'true'}, icon('broadcast-pin'), 'Base GNSS'),
                h('button', {className: `device-type-tab${monitoring ? ' is-active' : ''}`, type: 'button', 'data-device-type': 'monitoring', 'aria-pressed': monitoring ? 'true' : 'false'}, icon('activity'), 'Monitoring'),
            ),
            h('div', {className: 'device-totals', id: 'deviceTotals', hidden: true},
                h('span', null, h('b', {id: 'deviceCount'}), ' thiết bị'),
                h('span', null, h('i', {className: 'status-dot online'}), h('b', {id: 'onlineCount'}), ' trực tuyến'),
                h('span', null, h('i', {className: 'status-dot'}), h('b', {id: 'offlineCount'}), ' ngoại tuyến'),
            ),
        ),
        h('div', {id: 'monitoringPanel', className: 'monitoring-panel', hidden: !monitoring},
            h('div', {id: 'monitoringContent'}, h('p', {role: 'status'}, 'Đang tải dự án…')),
            h(DeviceTable, {monitoring: true}),
        ),
        h('div', {hidden: monitoring}, h(DeviceTable, null,
            h('div', {className: 'device-filters'},
                h('label', {className: 'search-box'}, icon('search'), h('input', {id: 'deviceSearch', type: 'search', placeholder: 'Tìm theo tên, phần cứng hoặc nhãn…', 'aria-label': 'Tìm kiếm thiết bị'})),
                h('label', {className: 'filter-field'}, icon('activity'),
                    h('select', {id: 'statusFilter', 'aria-label': 'Trạng thái'}, option('', 'Tất cả trạng thái'), option('online', 'Trực tuyến'), option('offline', 'Ngoại tuyến')),
                ),
                h('label', {className: 'filter-field'}, icon('folder2'), h('select', {id: 'networkFilter', 'aria-label': 'Dự án'}, option('', 'Tất cả dự án'))),
                h('label', {className: 'filter-field'}, icon('diagram-3'), h('select', {id: 'groupFilter', 'aria-label': 'Cụm', disabled: true}, option('', 'Tất cả cụm'))),
            ),
        )),
    );
}

function ProjectsPage() {
    return h('section', {className: 'dashboard-view', 'data-view-panel': 'projects', hidden: true},
        h(Heading, {
            kicker: 'Cấu trúc fleet', title: 'Dự án',
            description: 'Chọn một dự án để mở các cụm và trạm bên trong, hoặc dùng thao tác nhanh để cấu hình dự án.',
            actions: [h('button', {className: 'primary-button compact-button', id: 'createNetwork', type: 'button'}, icon('plus'), 'Tạo dự án')],
        }),
        h('div', {className: 'project-list-panel', id: 'projectListPanel'},
            h('article', {className: 'admin-card project-directory-card'},
                h('div', {className: 'card-heading'},
                    h('div', null, h('p', {className: 'dialog-kicker'}, 'Danh sách dự án'), h('h2', null, 'Tất cả dự án')),
                    h('span', {className: 'directory-count', id: 'projectCount'}, '0 dự án'),
                ),
                h('div', {className: 'project-list', id: 'projectList', 'aria-live': 'polite'}, h('p', {className: 'empty-state'}, 'Đang tải dự án…')),
            ),
        ),
        h('div', {className: 'project-detail-panel', id: 'projectDetailPanel', hidden: true},
            h('button', {className: 'project-back-button', id: 'backToProjects', type: 'button'}, icon('arrow-left'), 'Tất cả dự án'),
            h('article', {className: 'admin-card project-detail-card'},
                h('div', {className: 'project-detail-heading'},
                    h('div', null,
                        h('p', {className: 'dialog-kicker'}, 'Cài đặt dự án'),
                        h('h2', {id: 'selectedProjectName'}, 'Dự án'),
                        h('p', {className: 'card-copy', id: 'selectedProjectMeta'}),
                    ),
                    h('button', {className: 'secondary-button', id: 'openProjectSettings', type: 'button'}, icon('gear'), 'Cài đặt'),
                ),
                h('form', {className: 'inline-form', id: 'clusterForm'},
                    field('Tên cụm mới', h('input', {id: 'clusterName', placeholder: 'Ví dụ: Hà Nội · Cụm 01', maxLength: 120, required: true})),
                    h('button', {className: 'secondary-button', type: 'submit'}, icon('plus'), 'Thêm cụm'),
                ),
                h('div', {className: 'cluster-list', id: 'clusterList', 'aria-live': 'polite'}),
            ),
        ),
    );
}

function AuditPage() {
    return h('section', {className: 'dashboard-view', 'data-view-panel': 'audit', hidden: true},
        h(Heading, {kicker: 'Lịch sử bảo mật', title: 'Nhật ký hoạt động', description: 'Theo dõi thao tác điều khiển thiết bị, thành viên và cấu hình hệ thống.', actions: [h('button', {className: 'refresh-button', id: 'exportAudit', type: 'button'}, icon('download'), 'Xuất CSV')]}),
        h('article', {className: 'admin-card audit-page-card'},
            h('div', {className: 'audit-toolbar'}, field('Hành động', h('input', {id: 'auditAction', placeholder: 'Lọc theo hành động', 'aria-label': 'Lọc nhật ký theo hành động'})), h('button', {className: 'secondary-button', id: 'loadAudit', type: 'button'}, icon('arrow-clockwise'), 'Làm mới')),
            h('div', {className: 'audit-list', id: 'auditList'}, h('p', {className: 'empty-state'}, 'Đang tải nhật ký…')),
        ),
    );
}

function FirmwarePage() {
    return h('section', {className: 'dashboard-view firmware-page', 'data-view-panel': 'firmware', hidden: true},
        h(Heading, {
            kicker: 'Quản lý phát hành', title: 'Firmware',
            description: 'Quản lý các bản phát hành cho Rover Monitoring và Base 4G.',
            actions: [h('button', {className: 'refresh-button', id: 'refreshFirmwarePage', type: 'button'}, icon('arrow-repeat'), 'Đồng bộ kho firmware')],
        }),
        h('div', {className: 'firmware-tabs', role: 'tablist', 'aria-label': 'Loại firmware'},
            h('button', {className: 'firmware-tab is-active', id: 'firmwareTabRover', type: 'button', role: 'tab', 'aria-selected': true, 'aria-controls': 'firmwarePanelRover', tabIndex: 0, 'data-firmware-tab': 'rover'}, icon('broadcast-pin'), 'Rover Monitoring'),
            h('button', {className: 'firmware-tab', id: 'firmwareTabBase4G', type: 'button', role: 'tab', 'aria-selected': false, 'aria-controls': 'firmwarePanelBase4G', tabIndex: -1, 'data-firmware-tab': 'base4g'}, icon('cpu'), 'Base 4G'),
        ),
        h('p', {className: 'firmware-form-status', id: 'firmwareSyncStatus', role: 'status', hidden: true}),
        h('section', {className: 'firmware-tab-panel', id: 'firmwarePanelRover', role: 'tabpanel', 'aria-labelledby': 'firmwareTabRover', tabIndex: 0, 'data-firmware-panel': 'rover'},
            h('article', {className: 'admin-card firmware-upload-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Rover Monitoring'), h('h2', null, 'Tải firmware lên'))),
                h('form', {className: 'inline-form firmware-upload-form', id: 'roverFirmwareForm'},
                    field('Phiên bản', h('input', {id: 'roverFirmwareVersion', maxLength: 32, required: true, placeholder: 'Ví dụ: 1.0.1'})),
                    field('Tệp firmware (.bin)', h('input', {id: 'roverFirmwareFile', type: 'file', accept: '.bin,application/octet-stream', required: true})),
                    h('button', {className: 'primary-button', type: 'submit', id: 'uploadRoverFirmware'}, icon('cloud-arrow-up'), 'Tải lên'),
                ),
                h('p', {className: 'firmware-form-status', id: 'roverFirmwareUploadStatus', role: 'status', 'aria-live': 'polite', hidden: true}),
            ),
            h('article', {className: 'admin-card firmware-release-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Kho phát hành'), h('h2', null, 'Các phiên bản')), h('span', {className: 'directory-count', id: 'roverFirmwareReleaseCount'}, 'Đang tải…')),
                h('div', {className: 'firmware-release-list', id: 'roverFirmwareReleaseList', 'aria-live': 'polite'}, h('p', {className: 'empty-state'}, 'Đang tải danh sách firmware…')),
            ),
        ),
        h('section', {className: 'firmware-tab-panel', id: 'firmwarePanelBase4G', role: 'tabpanel', 'aria-labelledby': 'firmwareTabBase4G', tabIndex: 0, 'data-firmware-panel': 'base4g', hidden: true},
            h('article', {className: 'admin-card firmware-upload-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Base 4G'), h('h2', null, 'Tải firmware lên'))),
                h('form', {className: 'inline-form firmware-upload-form', id: 'baseFirmwareForm'},
                    field('Phiên bản', h('input', {id: 'baseFirmwareVersion', maxLength: 32, required: true, placeholder: 'Ví dụ: 1.0.1'})),
                    field('Tệp firmware (.bin)', h('input', {id: 'baseFirmwareFiles', type: 'file', accept: '.bin,application/octet-stream', required: true})),
                    h('button', {className: 'primary-button', type: 'submit', id: 'uploadBaseFirmware'}, icon('cloud-arrow-up'), 'Tải lên'),
                ),
                h('p', {className: 'firmware-form-status', id: 'baseFirmwareUploadStatus', role: 'status', 'aria-live': 'polite', hidden: true}),
            ),
            h('article', {className: 'admin-card firmware-release-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Kho phát hành'), h('h2', null, 'Các phiên bản')), h('span', {className: 'directory-count', id: 'baseFirmwareReleaseCount'}, 'Đang tải…')),
                h('div', {className: 'firmware-release-list', id: 'baseFirmwareReleaseList', 'aria-live': 'polite'}, h('p', {className: 'empty-state'}, 'Đang tải firmware Base 4G…')),
            ),
        ),
    );
}

function ManagementPage() {
    return h('section', {className: 'management-page'},
        h('aside', {className: 'management-sidebar'},
            h('div', {className: 'sidebar-label'}, 'Trung tâm quản trị'),
            h('nav', {className: 'management-nav', 'aria-label': 'Các mục quản trị'},
                h('button', {className: 'management-nav-item is-active', type: 'button', 'data-view': 'projects'}, icon('diagram-3'), h('span', null, 'Dự án')),
                h('button', {className: 'management-nav-item', type: 'button', 'data-view': 'users'}, icon('people'), h('span', null, 'Người dùng')),
                h('button', {className: 'management-nav-item', type: 'button', 'data-view': 'firmware'}, icon('cloud-arrow-up'), h('span', null, 'Firmware')),
                h('button', {className: 'management-nav-item', type: 'button', 'data-view': 'audit'}, icon('clock-history'), h('span', null, 'Nhật ký')),
            ),
        ),
        h('div', {className: 'management-body'},
            h('div', {className: 'management-content'},
                h('section', {className: 'operations-strip'}, h('div', null, h('p', {className: 'operations-label'}, 'Vận hành'), h('strong', {id: 'managementOperation'}, 'Hệ thống điều khiển sẵn sàng'), h('span', {id: 'managementOperationDetail'}, 'Chưa có sự cố đang mở')), h('button', {className: 'secondary-button', id: 'managementRefresh', type: 'button'}, icon('arrow-clockwise'), 'Làm mới')),
                h('div', {className: 'management-breadcrumb'}, h('span', null, 'Quản trị'), h('span', null, '/'), h('strong', {id: 'managementBreadcrumb'}, 'Dự án')),
                h(ProjectsPage), h(UsersPage), h(FirmwarePage), h(AuditPage),
            ),
        ),
    );
}

function RoverConnections({prefix}) {
    return h(React.Fragment, null,
        h('div', {className: 'rover-control-info'}, icon('lock'),
            h('span', null, 'MQTT sức khỏe và điều khiển'),
            h('strong', {id: prefix + 'Control'}, 'Theo cấu hình thiết bị')),
        h('h3', null, 'Gửi dữ liệu GNSS qua MQTT'),
        h('p', {className: 'field-help'}, 'Máy chủ bên dưới chỉ nhận dữ liệu GNSS. Để trống để tắt gửi dữ liệu.'),
        field('Máy chủ MQTT', h('input', {id: prefix + 'DataHost', placeholder: 'mqtt.example.com', maxLength: 253})),
        h('div', {className: 'rover-ntrip-grid'},
            field('Cổng', h('input', {id: prefix + 'DataPort', type: 'number', min: 1, max: 65535, defaultValue: 1883, onChange: event => {
                const mode = document.getElementById(prefix + 'DataTls');
                if (event.target.value === '8883') mode.value = 'tls';
                else if (event.target.value === '1883') mode.value = 'tcp';
            }})),
            field('Kết nối', h('select', {id: prefix + 'DataTls', onChange: event => {
                const port = document.getElementById(prefix + 'DataPort');
                if (['1883', '8883', ''].includes(port.value)) port.value = event.target.value === 'tls' ? '8883' : '1883';
            }}, option('tcp', 'MQTT · TCP'), option('tls', 'MQTT · TLS')))),
        h('p', {className: 'field-help'}, 'Cổng mặc định: 1883 (TCP), 8883 (TLS). Nhập cổng 8883 sẽ tự bật TLS.'),
        field('Topic chung NMEA và RTCM', h('input', {id: prefix + 'DataTopic', placeholder: 'device/{serial}/raw_data', maxLength: 256})),
        field('Tài khoản MQTT', h('input', {id: prefix + 'DataUsername', autoComplete: 'off', maxLength: 128})),
        field('Mật khẩu MQTT', h('input', {id: prefix + 'DataPassword', type: 'password', autoComplete: 'new-password', maxLength: 256})),
        h('p', {className: 'field-help', id: prefix + 'DataState'}),
    );
}

function Dialogs() {
    return [
        h('dialog', {className: 'provision-dialog', id: 'monitorOtaDialog', key: 'monitor-ota', 'aria-labelledby': 'monitorOtaTitle'},
            h('form', {className: 'provision-card', id: 'monitorOtaForm'},
                h('div', {className: 'dialog-head'}, h('h2', {id: 'monitorOtaTitle'}, 'Cập nhật OTA'), closeButton('monitorOtaDialog')),
                h('p', {id: 'monitorOtaDevice', className: 'field-help'}),
                h('div', {id: 'monitorWaterFiles'},
                    field('Phiên bản firmware', h('input', {id: 'monitorOtaVersion', name: 'version', maxLength: 32, required: true})),
                    field('Firmware Water Level (.bin)', h('input', {id: 'monitorOtaFile', name: 'firmware', type: 'file', accept: '.bin', required: true})),
                ),
                h('p', {id: 'monitorOtaStatus', className: 'field-help', role: 'status'}),
                h('div', {className: 'provision-actions'},
                    h('button', {type: 'button', className: 'secondary-button', 'data-close-dialog': 'monitorOtaDialog'}, 'Đóng'),
                    h('button', {id: 'monitorOtaSubmit', type: 'submit', className: 'primary-button'}, 'Cập nhật'),
                ),
            ),
        ),
        h('dialog', {className: 'provision-dialog', id: 'roverResetDialog', key: 'rover-reset'}, h('form', {className: 'provision-card', id: 'roverResetForm'}, h('div', {className: 'dialog-head'}, h('h2', null, 'Reset sạch Rover'), closeButton('roverResetDialog')), h('p', {className: 'field-help'}, 'Thao tác này xóa toàn bộ NVS, gồm cấu hình Wi‑Fi/4G đã lưu, danh tính và khóa Rover. Rover sẽ khởi động lại chưa thiết lập; kết nối lại phụ thuộc cấu hình mặc định trong firmware.'), h('p', {className: 'field-help'}, 'Nhập đúng ID thiết bị để xác nhận:'), h('code', {id: 'roverResetId'}), field('Xác nhận ID', h('input', {id: 'roverResetConfirm', autoComplete: 'off', required: true})), h('p', {className: 'provision-error', id: 'roverResetStatus', role: 'status', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'roverResetDialog'}, 'Hủy'), h('button', {className: 'danger-button', id: 'confirmRoverReset', type: 'submit'}, 'Xóa sạch NVS')))),
        h('dialog', {className: 'provision-dialog', id: 'agentResetDialog', key: 'agent-reset'}, h('form', {className: 'provision-card', id: 'agentResetForm'}, h('div', {className: 'dialog-head'}, h('h2', null, 'Reset mới Agent'), closeButton('agentResetDialog')), h('p', {className: 'field-help'}, 'Thao tác này xóa toàn bộ state, khóa xác thực và device ID cũ trên Pi, xóa thiết bị cũ khỏi danh sách và khởi động lại agent để nhận serial mới ở trạng thái chờ thiết lập.'), h('p', {className: 'field-help'}, 'Nhập đúng ID thiết bị để xác nhận:'), h('code', {id: 'agentResetId'}), field('Xác nhận ID', h('input', {id: 'agentResetConfirm', autoComplete: 'off', required: true})), h('p', {className: 'provision-error', id: 'agentResetStatus', role: 'status', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'agentResetDialog'}, 'Hủy'), h('button', {className: 'danger-button', id: 'confirmAgentReset', type: 'submit'}, 'Reset mới')))),
        h('dialog', {className: 'provision-dialog', id: 'baseRestartDialog', key: 'base-restart'}, h('form', {className: 'provision-card', id: 'baseRestartForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'geodetic-agent.service'), h('h2', null, 'Khởi động lại Base')), closeButton('baseRestartDialog')), h('div', {className: 'base-restart-check', id: 'baseRestartCheck', hidden: true}, h('span', {className: 'base-restart-check-icon', 'aria-hidden': 'true'}, icon('check-lg')), h('span', null, 'Xác thực thành công — đang khởi động lại service…')), h('div', {id: 'baseRestartPasswordWrap', hidden: true}, field('Mật khẩu sudo trên Pi', h('input', {id: 'baseRestartPassword', type: 'password', autoComplete: 'current-password', placeholder: 'Nhập mật khẩu sudo…'}))), h('div', {className: 'base-restart-progress-wrap', id: 'baseRestartProgressWrap', hidden: true}, h('div', {className: 'base-restart-progress'}, h('div', {className: 'base-restart-progress-bar', id: 'baseRestartProgressBar'})), h('span', {className: 'base-restart-progress-pct', id: 'baseRestartProgressPct'}, '0%')), h('p', {className: 'provision-status', id: 'baseRestartStatus', role: 'status', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'baseRestartDialog'}, 'Đóng'), h('button', {className: 'primary-button', id: 'confirmBaseRestart', type: 'submit', hidden: true}, 'Xác nhận')))),
        h('dialog', {className: 'provision-dialog', id: 'provisionDialog', key: 'provision', 'aria-labelledby': 'provisionTitle'}, h('form', {className: 'provision-card', id: 'provisionForm', onSubmit: (event) => event.preventDefault()}, h('div', {className: 'dialog-head'}, h('h2', {id: 'provisionTitle'}, 'Đặt tên agent'), closeButton('provisionDialog')), field('Tên thiết bị', h('input', {id: 'provisionName', maxLength: 160, required: true, placeholder: 'Ví dụ: Pi phòng máy 01'})), h('p', {className: 'provision-status', id: 'provisionStatus', role: 'status', 'aria-live': 'polite', hidden: true}), h('p', {className: 'provision-error', id: 'provisionError', role: 'alert', tabIndex: -1, hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', id: 'cancelProvision', type: 'button'}, 'Hủy'), h('button', {className: 'primary-button', id: 'submitProvision', type: 'submit'}, 'Kích hoạt agent')))),
        h('dialog', {className: 'provision-dialog', id: 'manageDeviceDialog', key: 'manage'}, h('form', {method: 'dialog', className: 'provision-card rover-manage-card', id: 'manageDeviceForm'}, h('div', {className: 'dialog-head'}, h('h2', {id: 'manageDeviceTitle'}, 'Quản lý agent'), closeButton('manageDeviceDialog')), field('Tên thiết bị', h('input', {id: 'manageDeviceName', maxLength: 160, required: true})), h('div', {id: 'manageDeviceProjectField', hidden: true}, field('Dự án đích', h('select', {id: 'manageDeviceProject', className: 'manage-select'}))), h('div', {id: 'manageDeviceGroupField'}, field('Cụm đích', h('select', {id: 'manageDeviceGroup', className: 'manage-select'}))), h('section', {id: 'manageRoverSection', hidden: true}, h('h3', null, 'Cấu hình Rover'), h('p', {className: 'field-help', id: 'roverNtripPermission', hidden: true}, 'Chỉ quản trị viên dự án mới được sửa cấu hình Rover.'), h('p', {className: 'field-help'}, 'Để trống mật khẩu để giữ mật khẩu cũ nếu máy chủ, cổng và tài khoản không đổi. Khi thay đổi, hãy nhập lại mật khẩu.'), field('WebSocket dự phòng (WSS)', h('input', {id: 'roverWebsocketUrl', type: 'url', pattern: 'wss://.+', title: 'Nhập địa chỉ wss://host hoặc wss://host:port', placeholder: 'wss://connect.aitogy.com:443', maxLength: 512, required: true, autoComplete: 'url'}), 'Kênh điều khiển dự phòng khi mất MQTT.'), field('Phiên bản NTRIP', h('select', {id: 'roverNtripVersion'}, option('1.0', 'NTRIP 1.0'), option('2.0', 'NTRIP 2.0'))), h('h4', null, 'Cấu hình NTRIP'), field('Caster host / IP', h('input', {id: 'roverNtripHost', maxLength: 253, autoComplete: 'off', required: true})), h('div', {className: 'rover-ntrip-grid'}, field('Port', h('input', {id: 'roverNtripPort', type: 'number', min: 1, max: 65535, defaultValue: 2101, required: true})), field('Mountpoint', h('input', {id: 'roverNtripMountpoint', maxLength: 128, required: true}))), field('NTRIP username', h('input', {id: 'roverNtripUsername', maxLength: 128, autoComplete: 'username'})), field('NTRIP password', h('input', {id: 'roverNtripPassword', type: 'password', maxLength: 256, autoComplete: 'new-password'})), h('p', {className: 'field-help', id: 'roverNtripPasswordState'}), h(RoverConnections, {prefix: 'roverNtrip'}), h('button', {className: 'secondary-button', id: 'updateRoverFirmware', type: 'button'}, icon('cloud-arrow-down'), 'Cập nhật firmware mới nhất')), h('p', {className: 'provision-error', id: 'manageDeviceError', role: 'alert', hidden: true}), h('p', {className: 'provision-error', id: 'roverFirmwareStatus', role: 'status', hidden: true}), h('section', {id: 'manageDangerSection', className: 'manage-danger-section', hidden: true}, h('h3', {className: 'manage-danger-title'}, 'Thu hồi & Reset thiết bị'), h('div', {className: 'manage-danger-row'}, h('div', {className: 'manage-danger-copy'}, h('strong', null, 'Gỡ liên kết'), h('small', {className: 'field-help'}, 'Thu hồi token, giữ nguyên ID cũ để đưa về danh sách chờ thiết lập.')), h('button', {className: 'secondary-button', id: 'unbindDevice', type: 'button'}, 'Gỡ liên kết')), h('div', {className: 'manage-danger-row'}, h('div', {className: 'manage-danger-copy'}, h('strong', null, 'Reset mới hoàn toàn'), h('small', {className: 'field-help'}, 'Xoá sạch ID & state trên Pi, xoá thiết bị cũ để lấy serial mới.')), h('button', {className: 'danger-button', id: 'resetAgentFromManage', type: 'button'}, 'Reset mới'))), h('div', {className: 'provision-actions manage-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'manageDeviceDialog'}, 'Hủy'), h('button', {className: 'secondary-button', id: 'moveDevice', type: 'button'}, 'Lưu vị trí'), h('button', {className: 'primary-button', type: 'submit'}, 'Lưu thay đổi')))),
        h('dialog', {className: 'provision-dialog', id: 'roverCreateDialog', key: 'rover-create'}, h('form', {className: 'provision-card rover-manage-card', id: 'roverCreateForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'ESP32 Rover Monitoring'), h('h2', null, 'Tạo Rover')), closeButton('roverCreateDialog')), h('p', {id: 'roverCreateProject', className: 'field-help'}), field('Chip Rover đang kết nối', h('select', {id: 'roverCreateDevice', required: true})), field('Tên Rover', h('input', {id: 'roverCreateName', maxLength: 160, required: true, placeholder: 'Ví dụ: Đạp 1'})), field('ID Rover', h('input', {id: 'roverCreateId', readOnly: true, 'aria-describedby': 'roverCreateIdHelp'})), h('p', {className: 'field-help', id: 'roverCreateIdHelp'}, 'ID cố định của chip, không đổi theo tên Rover.'), h('section', {id: 'roverCreateConfig'}, h('p', {className: 'field-help', id: 'roverCreatePermission', hidden: true}, 'Chỉ quản trị viên dự án mới được sửa cấu hình Rover.'), field('WebSocket dự phòng (WSS)', h('input', {id: 'roverCreateWebsocket', type: 'url', pattern: 'wss://.+', title: 'Nhập địa chỉ wss://host hoặc wss://host:port', placeholder: 'wss://connect.aitogy.com:443', maxLength: 512, required: true, defaultValue: 'wss://connect.aitogy.com:443', autoComplete: 'url'}), 'Chỉ dùng khi MQTT lỗi. Nhập wss://host hoặc wss://host:port (mặc định 443); Connect tự thêm đường dẫn, serial và token.'), field('Phiên bản NTRIP', h('select', {id: 'roverCreateVersion'}, option('1.0', 'NTRIP 1.0'), option('2.0', 'NTRIP 2.0'))), h('h3', null, 'Cấu hình NTRIP'), field('Caster host / IP', h('input', {id: 'roverCreateHost', maxLength: 253, required: true})), h('div', {className: 'rover-ntrip-grid'}, field('Port', h('input', {id: 'roverCreatePort', type: 'number', min: 1, max: 65535, defaultValue: 2101, required: true})), field('Mountpoint', h('input', {id: 'roverCreateMountpoint', maxLength: 128, required: true}))), field('NTRIP username', h('input', {id: 'roverCreateUsername', maxLength: 128, autoComplete: 'username'})), field('NTRIP password', h('input', {id: 'roverCreatePassword', type: 'password', maxLength: 256, autoComplete: 'new-password'})), h(RoverConnections, {prefix: 'roverCreate'})), h('p', {className: 'provision-error', id: 'roverCreateError', role: 'alert', hidden: true}), h('p', {className: 'field-help', id: 'roverCreateStatus', role: 'status', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'roverCreateDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'submitRoverCreate', type: 'submit'}, 'Tạo và cấu hình Rover')))),
        h('dialog', {className: 'provision-dialog', id: 'pairingDialog', key: 'pairing', 'aria-labelledby': 'pairingTitle'},
            h('form', {className: 'provision-card', id: 'pairingForm'},
                h('div', {className: 'dialog-head'}, h('h2', {id: 'pairingTitle'}, 'Thiết lập Pi / Linux'), closeButton('pairingDialog')),
                h('p', {id: 'pairingDeviceLabel', className: 'field-help'}),
                field('Tên thiết bị', h('input', {id: 'pairingName', maxLength: 160, required: true})),
                field('Chức năng', h('select', {id: 'pairingRole', className: 'manage-select', required: true}, option('', 'Chọn chức năng'), option('fixed_base', 'Base GNSS'), option('environment_monitoring', 'Monitoring'))),
                h('div', {id: 'pairingPlacement', hidden: true},
                    field('Dự án', h('select', {id: 'pairingNetwork', className: 'manage-select', required: true})),
                    h('div', {id: 'pairingGroupField', hidden: true}, field('Cụm', h('select', {id: 'pairingGroup', className: 'manage-select', required: true}))),
                ),
                h('p', {className: 'provision-status', id: 'pairingProgress', role: 'status', hidden: true}),
                h('p', {className: 'provision-error', id: 'pairingError', role: 'alert', hidden: true}),
                h('div', {className: 'provision-actions'},
                    h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'pairingDialog'}, 'Hủy'),
                    h('button', {className: 'primary-button', id: 'submitPiSetup', type: 'submit'}, 'Thiết lập'),
                ),
            ),
        ),
        h('dialog', {className: 'feature-dialog', id: 'inventoryDialog', key: 'inventory'}, h('div', {className: 'feature-card'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Hồ sơ thiết bị'), h('h2', {id: 'inventoryTitle'}, 'Thông tin phần cứng')), closeButton('inventoryDialog')), h('div', {id: 'inventoryContent'}))),
        h('dialog', {className: 'feature-dialog health-dialog', id: 'healthDialog', key: 'health'}, h('div', {className: 'feature-card'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Telemetry trực tiếp'), h('h2', {id: 'healthTitle'}, 'Sức khỏe agent')), closeButton('healthDialog')), h('div', {id: 'healthContent'}))),
        h('dialog', {className: 'feature-dialog', id: 'tagsDialog', key: 'labels'}, h('form', {method: 'dialog', className: 'feature-card', id: 'tagsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Siêu dữ liệu tùy chọn'), h('h2', {id: 'tagsTitle'}, 'Nhãn thiết bị')), closeButton('tagsDialog')), h('p', {className: 'feature-copy'}, 'Mỗi dòng một cặp key=value để tìm kiếm chéo giữa các dự án, ví dụ location=hanoi.'), h('textarea', {id: 'tagsInput', className: 'tags-input', rows: 8, maxLength: 5184, placeholder: 'location=hanoi\nenvironment=production'}), h('p', {className: 'feature-error', id: 'tagsError', hidden: true}), h('div', {className: 'feature-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'tagsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveTagsButton', type: 'submit'}, 'Lưu nhãn')))),
        h('dialog', {className: 'provision-dialog', id: 'sensorConfigDialog', key: 'sensor-config', 'aria-labelledby': 'sensorConfigTitle'}, h('form', {method: 'dialog', className: 'provision-card rover-manage-card', id: 'sensorConfigForm'},
            h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Cấu hình cảm biến'), h('h2', {id: 'sensorConfigTitle'}, 'QN.MD01')), closeButton('sensorConfigDialog')),
            h('h3', null, 'Broker phụ'),
            h('div', {style: {display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 110px', gap: '12px'}},
                field('Host / IP', h('input', {id: 'sensorAltHost', placeholder: 'aitogy.click (trống để tắt)', autoComplete: 'off'})),
                field('Port', h('input', {id: 'sensorAltPort', type: 'number', min: '1', max: '65535', placeholder: '1883'})),
            ),
            field('Giao thức', h('select', {id: 'sensorAltTls', className: 'manage-select'},
                option('0', 'MQTT (Không mã hóa)'),
                option('1', 'MQTT TLS (SSL)'),
            )),
            h('div', {style: {display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '12px'}},
                field('Username', h('input', {id: 'sensorAltUser', placeholder: 'mqttUser', autoComplete: 'off'})),
                field('Password', h('input', {id: 'sensorAltPass', type: 'password', placeholder: 'Để trống giữ nguyên', autoComplete: 'new-password'})),
            ),
            h('h3', null, 'Thông số đo'),
            h('div', {style: {display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '12px'}},
                field('Chu kỳ gửi (giây)', h('input', {id: 'sensorIntervalInput', type: 'number', min: '1', step: '1', placeholder: '5'})),
                field('Bù cao độ (m)', h('input', {id: 'sensorOffsetInput', type: 'number', step: '0.001', placeholder: '0'})),
            ),
            h('p', {className: 'provision-error', id: 'sensorConfigError', role: 'alert', hidden: true}),
            h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'sensorConfigDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveSensorConfigButton', type: 'submit'}, 'Lưu cấu hình')),
        )),
        h('dialog', {className: 'provision-dialog', id: 'networkDialog', key: 'network'}, h('form', {method: 'dialog', className: 'provision-card', id: 'networkForm'}, h('div', {className: 'dialog-head'}, h('h2', null, 'Tạo dự án'), closeButton('networkDialog')), field('Tên dự án', h('input', {id: 'networkName', maxLength: 160, required: true, placeholder: 'Ví dụ: Hệ thống miền Bắc'})), h('p', {className: 'provision-error', id: 'networkError', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'networkDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'submitNetwork', type: 'submit'}, 'Tạo dự án')))),
        h('dialog', {className: 'provision-dialog', id: 'projectSettingsDialog', key: 'project-settings'}, h('form', {method: 'dialog', className: 'provision-card', id: 'projectSettingsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Cài đặt dự án'), h('h2', null, 'Thông tin dự án')), closeButton('projectSettingsDialog')), field('Tên dự án', h('input', {id: 'projectSettingsName', maxLength: 160, required: true})), h('p', {className: 'provision-error', id: 'projectSettingsError', role: 'alert', hidden: true}), h('div', {className: 'provision-actions settings-actions'}, h('button', {className: 'danger-button', id: 'deleteProject', type: 'button'}, icon('trash3'), 'Xóa dự án'), h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'projectSettingsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveProjectSettings', type: 'submit'}, 'Lưu thay đổi')))),
        h('dialog', {className: 'provision-dialog', id: 'clusterSettingsDialog', key: 'cluster-settings'}, h('form', {method: 'dialog', className: 'provision-card', id: 'clusterSettingsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Cài đặt cụm'), h('h2', null, 'Thông tin cụm')), closeButton('clusterSettingsDialog')), field('Tên cụm', h('input', {id: 'clusterSettingsName', maxLength: 120, required: true})), h('p', {className: 'provision-error', id: 'clusterSettingsError', role: 'alert', hidden: true}), h('div', {className: 'provision-actions settings-actions'}, h('button', {className: 'danger-button', id: 'deleteCluster', type: 'button'}, icon('trash3'), 'Xóa cụm'), h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'clusterSettingsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveClusterSettings', type: 'submit'}, 'Lưu thay đổi')))),
        h(AddUserDialog),
        h(EditUserDialog),
    ];
}

function DashboardShell({onReady}) {
    React.useLayoutEffect(() => { onReady(); }, [onReady]);
    const [locationRevision, setLocationRevision] = React.useState(0);
    const [mobileBaseVisited, setMobileBaseVisited] = React.useState(location.pathname === '/mobile-base');
    const initialLocationMounted = React.useRef(false);
    React.useEffect(() => {
        const syncLocation = () => {
            setLocationRevision((revision) => revision + 1);
            if (location.pathname === '/mobile-base') setMobileBaseVisited(true);
        };
        window.addEventListener('popstate', syncLocation);
        window.addEventListener('connect:navigate', syncLocation);
        return () => {
            window.removeEventListener('popstate', syncLocation);
            window.removeEventListener('connect:navigate', syncLocation);
        };
    }, []);
    React.useEffect(() => {
        if (!initialLocationMounted.current) {
            initialLocationMounted.current = true;
            return;
        }
        document.dispatchEvent(new CustomEvent('connect:route-mounted', {detail: {pathname: location.pathname}}));
    }, [locationRevision]);
    const management = location.pathname === '/management';
    const isDevices = location.pathname === '/devices';
    const mobileBase = location.pathname === '/mobile-base';
    const overview = h(DashboardOverviewPage, {hidden: management || isDevices || mobileBase});
    const devices = h(DevicesPage, {hidden: management || !isDevices});
    return h('div', {className: `dashboard-shell${management ? ' is-management' : ''}`},
        h(Header),
        h('main', {className: 'dashboard-main dashboard-container', hidden: management},
            overview,
            devices,
            mobileBaseVisited && h('div', {hidden: !mobileBase}, h(MobileBasePage)),
        ),
        h('main', {className: 'dashboard-main management-main', hidden: !management}, h(ManagementPage)),
        h(Dialogs),
    );
}

export function mountDashboard() {
    const mount = document.getElementById('app-root');
    if (!mount || !window.ReactDOM?.createRoot) throw new Error('React runtime unavailable');
    return new Promise((resolve) => {
        window.ReactDOM.createRoot(mount).render(h(DashboardShell, {onReady: resolve}));
    });
}
