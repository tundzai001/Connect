const h = React.createElement;

const icon = (name) => h('i', {className: `bi bi-${name}`, 'aria-hidden': 'true'});
const closeButton = (id, label = 'Đóng') => h('button', {
    className: 'dialog-close', type: 'button', 'data-close-dialog': id, 'aria-label': label,
}, icon('x-lg'));
const option = (value, label) => h('option', {value}, label);
const field = (label, control, hint = '') => h('label', {className: 'form-field'}, h('span', null, label), control, hint && h('small', {className: 'field-help'}, hint));

function Header() {
    const management = location.pathname === '/management';
    const nav = [
        ['/dashboard', 'hdd-stack', 'Thiết bị', !management],
        ['/management', 'sliders', 'Quản trị', management],
    ];
    return h('header', {className: 'connect-header'}, h('div', {className: 'dashboard-container header-main'},
        h('a', {className: 'connect-brand', href: '/', 'aria-label': 'Aitogy Monitoring — Trang chủ'},
            h('span', {className: 'brand-plate', style: {width: '76px', display: 'block', flex: '0 0 auto'}}, h('img', {src: '/assets/aitogy.png', width: '759', height: '329', alt: 'Aitogy', style: {width: '100%', height: 'auto', display: 'block'}})),
            h('span', {className: 'connect-brand-name', style: {marginLeft: '10px'}}, h('strong', null, 'Aitogy'), h('small', null, 'Monitoring')),
        ),
        h('nav', {className: 'dashboard-nav', 'aria-label': 'Điều hướng chính'},
            ...nav.map(([href, glyph, label, active]) => h('a', {
                className: `nav-button${active ? ' is-active' : ''}`, href,
            }, icon(glyph), h('span', null, label))),
        ),
        h('div', {className: 'header-tools'},
            h('div', {className: 'header-health'}, h('span', {className: 'status-dot', id: 'controlDot'}), h('i', {className: 'control-icon bi bi-arrow-repeat', id: 'controlIcon', 'aria-hidden': 'true'}), h('span', {id: 'controlStatus'}, 'Đang kiểm tra MQTT')),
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
        h('div', null, h('p', {className: 'page-kicker'}, kicker), h('h1', null, title), h('p', {className: 'page-description'}, description)),
        h('div', {className: 'page-actions'}, ...actions),
    );
}

function DeviceTable() {
    const columns = ['Thiết bị', 'Phiên bản agent', 'Phần cứng', 'Sức khỏe', 'Lần cuối hoạt động'];
    return h('div', {className: 'device-table-card'},
        h('div', {className: 'table-scroll'}, h('table', {className: 'device-table'},
            h('caption', {className: 'sr-only'}, 'Danh sách thiết bị đã đăng ký'),
            h('thead', null, h('tr', null, ...columns.map((label) => h('th', {scope: 'col'}, label)), h('th', {scope: 'col', className: 'action-column'}, 'Thao tác'))),
            h('tbody', {id: 'deviceList'}, h('tr', null, h('td', {className: 'table-message', colSpan: 6}, 'Đang tải thiết bị…'))),
        )),
        h('div', {className: 'table-footer'}, h('span', {id: 'pageSummary'}, 'Đang tải danh sách thiết bị'), h('nav', {className: 'pagination', id: 'pagination', 'aria-label': 'Phân trang thiết bị'})),
    );
}

function DevicesPage() {
    return h('section', {className: 'dashboard-view devices-page is-active', 'data-view-panel': 'devices'},
        h(Heading, {
            kicker: 'Điều khiển fleet', title: 'Thiết bị',
            description: 'Tìm kiếm, kiểm tra và kết nối an toàn tới mọi Linux agent.',
            actions: [
                h('span', {className: 'sync-label', id: 'lastUpdated'}, 'Chưa đồng bộ'),
                h('button', {className: 'refresh-button', id: 'refreshButton', type: 'button'}, icon('arrow-clockwise'), 'Làm mới'),
                h('button', {className: 'primary-button compact-button', id: 'openPairing', type: 'button'}, icon('plus'), 'Thêm agent'),
            ],
        }),
        h('div', {className: 'fleet-metrics', 'aria-label': 'Tổng quan fleet'},
            h('article', {className: 'metric-card metric-card-total'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Tổng fleet'), icon('hdd-stack')),
                h('strong', {className: 'metric-value', id: 'metricTotal'}, '—'),
                h('span', {className: 'metric-note'}, 'thiết bị đã đăng ký'),
            ),
            h('article', {className: 'metric-card metric-card-online'},
                h('div', {className: 'metric-card-head'}, h('span', {className: 'metric-label'}, 'Đang online'), h('span', {className: 'metric-status-dot'})),
                h('strong', {className: 'metric-value', id: 'metricOnline'}, '—'),
                h('span', {className: 'metric-note'}, 'đang gửi heartbeat'),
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
        h('div', {className: 'device-filters'},
            h('label', {className: 'search-box'}, icon('search'), h('input', {id: 'deviceSearch', type: 'search', placeholder: 'Tìm theo tên, phần cứng, trạng thái hoặc nhãn…', 'aria-label': 'Tìm kiếm thiết bị'})),
            h('select', {id: 'statusFilter', className: 'status-filter', 'aria-label': 'Lọc theo trạng thái'}, option('', 'Tất cả trạng thái'), option('online', 'Đang online'), option('offline', 'Ngoại tuyến'), option('unprovisioned', 'Cần thiết lập')),
            h('div', {className: 'workspace-filters'},
                h('label', {className: 'filter-field'}, h('span', null, 'Dự án'), h('select', {id: 'networkFilter'}, option('', 'Tất cả dự án'))),
                h('label', {className: 'filter-field'}, h('span', null, 'Cụm'), h('select', {id: 'groupFilter', disabled: true}, option('', 'Tất cả cụm'))),
            ),
        ),
        h(DeviceTable),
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

function UsersPage() {
    return h('section', {className: 'dashboard-view', 'data-view-panel': 'users', hidden: true},
        h(Heading, {kicker: 'Phân quyền truy cập', title: 'Người dùng', description: 'Quản lý thành viên dự án, vai trò và quyền mở shell đặc quyền.'}),
        h('div', {className: 'admin-toolbar'}, h('label', {className: 'filter-field'}, h('span', null, 'Dự án'), h('select', {id: 'userProjectSelect'}, option('', 'Chọn một dự án')))),
        h('div', {className: 'admin-grid users-grid'},
            h('article', {className: 'admin-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Quyền truy cập dự án'), h('h2', null, 'Thành viên'))),
                h('div', {className: 'member-list', id: 'memberList'}, h('p', {className: 'empty-state'}, 'Chọn dự án để xem thành viên.')),
            ),
            h('article', {className: 'admin-card'},
                h('div', {className: 'card-heading'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Tài khoản'), h('h2', null, 'Thêm người dùng'))),
                h('form', {className: 'invite-form', id: 'inviteForm'},
                    field('Cách thêm người dùng', h('select', {id: 'inviteMode'}, option('account', 'Tạo tài khoản'), option('invite', 'Mời qua email'))),
                    h('div', {id: 'accountUserFields'},
                        field('Tên tài khoản', h('input', {id: 'inviteUsername', type: 'text', minLength: 3, maxLength: 128, required: true, placeholder: 'nguyen.van.a'})),
                        field('Mật khẩu', h('input', {id: 'invitePassword', type: 'password', minLength: 8, required: true, 'aria-describedby': 'passwordRequirements', placeholder: 'Ít nhất 8 ký tự'})),
                        h('ul', {className: 'password-requirements', id: 'passwordRequirements', 'aria-live': 'polite'},
                            h('li', {'data-password-rule': 'length'}, 'Ít nhất 8 ký tự'),
                            h('li', {'data-password-rule': 'lower'}, 'Ít nhất 1 chữ thường'),
                            h('li', {'data-password-rule': 'upper'}, 'Ít nhất 1 chữ hoa'),
                            h('li', {'data-password-rule': 'digit'}, 'Ít nhất 1 chữ số'),
                            h('li', {className: 'recommendation'}, 'Khuyến nghị: thêm ký tự đặc biệt'),
                        ),
                    ),
                    h('div', {id: 'emailInviteFields', hidden: true},
                        field('Email người nhận', h('input', {id: 'inviteEmail', type: 'email', maxLength: 320, placeholder: 'user@example.com'}), 'Hệ thống tạo lời mời; việc gửi email tự động chưa được cấu hình.'),
                    ),
                    field('Vai trò', h('select', {id: 'inviteRole'}, option('viewer', 'Chỉ xem'), option('member', 'Thành viên'), option('admin', 'Quản trị viên'))),
                    h('button', {className: 'primary-button compact-button', type: 'submit'}, 'Thực hiện'),
                ),
                h('p', {className: 'form-message', id: 'inviteMessage', hidden: true}),
                h('div', {className: 'pending-list', id: 'pendingList'}),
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

function ManagementPage() {
    return h('section', {className: 'management-page'},
        h('aside', {className: 'management-sidebar'},
            h('a', {className: 'management-brand', href: '/management', 'aria-label': 'Aitogy Connect - Trung tâm quản trị'}, h('span', {className: 'connect-brand-mark'}, icon('broadcast-pin')), h('span', {className: 'connect-brand-name'}, h('strong', null, 'Aitogy'), h('small', null, 'Connect'))),
            h('div', {className: 'sidebar-label'}, 'Trung tâm quản trị'),
            h('nav', {className: 'management-nav', 'aria-label': 'Các mục quản trị'},
                h('button', {className: 'management-nav-item is-active', type: 'button', 'data-view': 'projects'}, icon('diagram-3'), h('span', null, 'Dự án')),
                h('button', {className: 'management-nav-item', type: 'button', 'data-view': 'users'}, icon('people'), h('span', null, 'Người dùng')),
                h('button', {className: 'management-nav-item', type: 'button', 'data-view': 'audit'}, icon('clock-history'), h('span', null, 'Nhật ký')),
            ),
            h('div', {className: 'sidebar-footer'}, h('a', {className: 'management-nav-item', href: '/dashboard'}, icon('hdd-stack'), h('span', null, 'Thiết bị')), h('span', {className: 'sidebar-version'}, 'Aitogy Connect')),
        ),
        h('div', {className: 'management-body'},
            h('header', {className: 'management-topbar'},
                h('div', {className: 'management-topbar-title'}, icon('grid-1x2'), h('strong', null, 'Trung tâm quản trị')),
                h('div', {className: 'management-topbar-tools'},
                    h('div', {className: 'header-health'}, h('span', {className: 'status-dot', id: 'controlDot'}), h('i', {className: 'control-icon bi bi-arrow-repeat', id: 'controlIcon', 'aria-hidden': 'true'}), h('span', {id: 'controlStatus'}, 'Đang kiểm tra MQTT')),
                    h('div', {className: 'account-controls'}, h('span', {className: 'account-email', id: 'accountEmail'}, 'Đang tải tài khoản…'), h('span', {className: 'avatar-button', id: 'avatarInitial'}, 'A'), h('button', {className: 'logout-button', id: 'logoutButton', type: 'button'}, 'Đăng xuất')),
                ),
            ),
            h('div', {className: 'management-content'},
                h('section', {className: 'operations-strip'}, h('div', null, h('p', {className: 'operations-label'}, 'Vận hành'), h('strong', {id: 'managementOperation'}, 'Hệ thống điều khiển sẵn sàng'), h('span', {id: 'managementOperationDetail'}, 'Chưa có sự cố đang mở')), h('button', {className: 'secondary-button', id: 'managementRefresh', type: 'button'}, icon('arrow-clockwise'), 'Làm mới')),
                h('div', {className: 'management-breadcrumb'}, h('span', null, 'Quản trị'), h('span', null, '/'), h('strong', {id: 'managementBreadcrumb'}, 'Dự án')),
                h(ProjectsPage), h(UsersPage), h(AuditPage),
            ),
        ),
    );
}

function Dialogs() {
    return [
        h('dialog', {className: 'provision-dialog', id: 'provisionDialog', key: 'provision', 'aria-labelledby': 'provisionTitle'}, h('form', {className: 'provision-card', id: 'provisionForm', onSubmit: (event) => event.preventDefault()}, h('div', {className: 'dialog-head'}, h('h2', {id: 'provisionTitle'}, 'Đặt tên agent'), closeButton('provisionDialog')), field('Tên thiết bị', h('input', {id: 'provisionName', maxLength: 160, required: true, placeholder: 'Ví dụ: Pi phòng máy 01'})), h('p', {className: 'provision-status', id: 'provisionStatus', role: 'status', 'aria-live': 'polite', hidden: true}), h('p', {className: 'provision-error', id: 'provisionError', role: 'alert', tabIndex: -1, hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', id: 'cancelProvision', type: 'button'}, 'Hủy'), h('button', {className: 'primary-button', id: 'submitProvision', type: 'submit'}, 'Kích hoạt agent')))),
        h('dialog', {className: 'provision-dialog', id: 'manageDeviceDialog', key: 'manage'}, h('form', {method: 'dialog', className: 'provision-card', id: 'manageDeviceForm'}, h('div', {className: 'dialog-head'}, h('h2', {id: 'manageDeviceTitle'}, 'Quản lý agent'), closeButton('manageDeviceDialog')), field('Tên thiết bị', h('input', {id: 'manageDeviceName', maxLength: 160, required: true})), field('Cụm đích', h('select', {id: 'manageDeviceGroup', className: 'manage-select'})), h('p', {className: 'provision-error', id: 'manageDeviceError', hidden: true}), h('div', {className: 'provision-actions manage-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'manageDeviceDialog'}, 'Hủy'), h('button', {className: 'secondary-button', id: 'moveDevice', type: 'button'}, 'Đổi cụm'), h('button', {className: 'primary-button', type: 'submit'}, 'Lưu thay đổi'), h('button', {className: 'danger-button', id: 'unbindDevice', type: 'button'}, 'Gỡ liên kết')))),
        h('dialog', {className: 'provision-dialog', id: 'pairingDialog', key: 'pairing'}, h('form', {method: 'dialog', className: 'provision-card', id: 'pairingForm'}, h('div', {className: 'dialog-head'}, h('h2', null, 'Kết nối agent mới'), closeButton('pairingDialog')), field('Dự án', h('select', {id: 'pairingNetwork', className: 'manage-select', required: true})), field('Cụm', h('select', {id: 'pairingGroup', className: 'manage-select', required: true})), h('p', {className: 'provision-error', id: 'pairingError', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'pairingDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'createPairingToken', type: 'submit'}, 'Tạo token')), h('div', {className: 'pairing-result', id: 'pairingResult', hidden: true}, h('p', {className: 'field-help'}, 'Chạy lệnh dưới đây trên máy Linux cần kết nối.'), h('textarea', {id: 'pairingToken', rows: 3, readOnly: true, 'aria-label': 'Token ghép nối'}), h('button', {className: 'secondary-button', id: 'copyPairingToken', type: 'button'}, 'Sao chép token'), h('textarea', {id: 'pairingCommand', rows: 4, readOnly: true, 'aria-label': 'Lệnh cài đặt agent'})))),
        h('dialog', {className: 'feature-dialog', id: 'inventoryDialog', key: 'inventory'}, h('div', {className: 'feature-card'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Hồ sơ thiết bị'), h('h2', {id: 'inventoryTitle'}, 'Thông tin phần cứng')), closeButton('inventoryDialog')), h('div', {id: 'inventoryContent'}))),
        h('dialog', {className: 'feature-dialog health-dialog', id: 'healthDialog', key: 'health'}, h('div', {className: 'feature-card'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Telemetry trực tiếp'), h('h2', {id: 'healthTitle'}, 'Sức khỏe agent')), closeButton('healthDialog')), h('div', {id: 'healthContent'}))),
        h('dialog', {className: 'feature-dialog', id: 'tagsDialog', key: 'labels'}, h('form', {method: 'dialog', className: 'feature-card', id: 'tagsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Siêu dữ liệu tùy chọn'), h('h2', {id: 'tagsTitle'}, 'Nhãn thiết bị')), closeButton('tagsDialog')), h('p', {className: 'feature-copy'}, 'Mỗi dòng một cặp key=value để tìm kiếm chéo giữa các dự án, ví dụ location=hanoi.'), h('textarea', {id: 'tagsInput', className: 'tags-input', rows: 8, maxLength: 5184, placeholder: 'location=hanoi\nenvironment=production'}), h('p', {className: 'feature-error', id: 'tagsError', hidden: true}), h('div', {className: 'feature-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'tagsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveTagsButton', type: 'submit'}, 'Lưu nhãn')))),
        h('dialog', {className: 'provision-dialog', id: 'networkDialog', key: 'network'}, h('form', {method: 'dialog', className: 'provision-card', id: 'networkForm'}, h('div', {className: 'dialog-head'}, h('h2', null, 'Tạo dự án'), closeButton('networkDialog')), h('p', {className: 'provision-copy'}, 'Một cụm mặc định sẽ được tạo tự động để bạn bắt đầu.'), field('Tên dự án', h('input', {id: 'networkName', maxLength: 160, required: true, placeholder: 'Ví dụ: Hệ thống miền Bắc'})), h('p', {className: 'provision-error', id: 'networkError', hidden: true}), h('div', {className: 'provision-actions'}, h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'networkDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'submitNetwork', type: 'submit'}, 'Tạo dự án')))),
        h('dialog', {className: 'provision-dialog', id: 'projectSettingsDialog', key: 'project-settings'}, h('form', {method: 'dialog', className: 'provision-card', id: 'projectSettingsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Cài đặt dự án'), h('h2', null, 'Thông tin dự án')), closeButton('projectSettingsDialog')), field('Tên dự án', h('input', {id: 'projectSettingsName', maxLength: 160, required: true})), h('p', {className: 'provision-error', id: 'projectSettingsError', role: 'alert', hidden: true}), h('div', {className: 'provision-actions settings-actions'}, h('button', {className: 'danger-button', id: 'deleteProject', type: 'button'}, icon('trash3'), 'Xóa dự án'), h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'projectSettingsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveProjectSettings', type: 'submit'}, 'Lưu thay đổi')))),
        h('dialog', {className: 'provision-dialog', id: 'clusterSettingsDialog', key: 'cluster-settings'}, h('form', {method: 'dialog', className: 'provision-card', id: 'clusterSettingsForm'}, h('div', {className: 'dialog-head'}, h('div', null, h('p', {className: 'dialog-kicker'}, 'Cài đặt cụm'), h('h2', null, 'Thông tin cụm')), closeButton('clusterSettingsDialog')), field('Tên cụm', h('input', {id: 'clusterSettingsName', maxLength: 120, required: true})), h('p', {className: 'provision-error', id: 'clusterSettingsError', role: 'alert', hidden: true}), h('div', {className: 'provision-actions settings-actions'}, h('button', {className: 'danger-button', id: 'deleteCluster', type: 'button'}, icon('trash3'), 'Xóa cụm'), h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'clusterSettingsDialog'}, 'Hủy'), h('button', {className: 'primary-button', id: 'saveClusterSettings', type: 'submit'}, 'Lưu thay đổi')))),
    ];
}

function DashboardShell({onReady}) {
    React.useLayoutEffect(() => { onReady(); }, [onReady]);
    const management = location.pathname === '/management';
    return h('div', {className: 'dashboard-shell'}, management ? h('main', {className: 'dashboard-main management-main'}, h(ManagementPage)) : h(Header), management ? null : h('main', {className: 'dashboard-main dashboard-container'}, h(DevicesPage)), h(Dialogs));
}

export function mountDashboard() {
    const mount = document.getElementById('app-root');
    if (!mount || !window.ReactDOM?.createRoot) throw new Error('React runtime unavailable');
    return new Promise((resolve) => {
        window.ReactDOM.createRoot(mount).render(h(DashboardShell, {onReady: resolve}));
    });
}
