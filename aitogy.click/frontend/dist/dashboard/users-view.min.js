const h = React.createElement;

const icon = (name) => h('i', {className: `bi bi-${name}`, 'aria-hidden': 'true'});
const closeButton = (id, label = 'Đóng') => h('button', {
    className: 'dialog-close', type: 'button', 'data-close-dialog': id, 'aria-label': label,
}, icon('x-lg'));
const option = (value, label) => h('option', {value}, label);
const field = (label, control, hint = '') => h('label', {className: 'form-field'}, h('span', null, label), control, hint && h('small', {className: 'field-help'}, hint));

export function UserAdministrationHeader() {
    return h('div', {className: 'user-admin-header-card'},
        h('div', {className: 'user-admin-header-left'},
            h('div', {className: 'user-admin-icon-box'}, icon('people-fill')),
            h('div', {className: 'user-admin-header-text'},
                h('h1', {className: 'user-admin-title'}, 'User Administration'),
                h('p', {className: 'user-admin-subtitle'}, 'Manage roles, Tài khoản stale, device Quyền, và Quyền truy cập Mountpoint.'),
            ),
        ),
        h('button', {className: 'primary-button user-admin-add-btn', id: 'openAddUser', type: 'button'},
            icon('plus-lg'),
            h('span', null, 'Thêm người dùng'),
        ),
    );
}

export function UserTableToolbar() {
    return h('div', {className: 'user-table-toolbar'},
        h('div', {className: 'user-search-wrapper'},
            icon('search'),
            h('input', {
                id: 'userSearchInput',
                type: 'search',
                placeholder: 'Tìm Tên đăng nhập, Tên hoặc vai trò',
                'aria-label': 'Tìm Tên đăng nhập, Tên hoặc vai trò',
            }),
        ),
        h('div', {className: 'user-filters-right'},
            h('select', {id: 'userProjectSelect', className: 'user-filter-select', 'aria-label': 'Chọn dự án'},
                option('', 'Chọn một dự án'),
            ),
            h('select', {id: 'userRoleFilter', className: 'user-filter-select', 'aria-label': 'Lọc vai trò'},
                option('', 'Tất cả vai trò'),
                option('admin', 'Quản trị'),
                option('member', 'Điều phối viên'),
                option('viewer', 'Người xem'),
            ),
            h('select', {id: 'userStatusFilter', className: 'user-filter-select', 'aria-label': 'Lọc trạng thái'},
                option('', 'Tất cả trạng thái'),
                option('active', 'Đang hoạt động'),
                option('pending', 'Chờ xác nhận'),
            ),
        ),
    );
}

export function UserTable() {
    return h('div', {className: 'user-table-card'},
        h('div', {className: 'user-table-responsive'},
            h('table', {className: 'user-data-table'},
                h('thead', null,
                    h('tr', null,
                        h('th', {className: 'col-id'}, 'ID'),
                        h('th', {className: 'col-username'}, 'TÊN ĐĂNG NHẬP'),
                        h('th', {className: 'col-fullname'}, 'HỌ VÀ TÊN'),
                        h('th', {className: 'col-role'}, 'VAI TRÒ'),
                        h('th', {className: 'col-status'}, 'TRẠNG THÁI'),
                        h('th', {className: 'col-actions'}, 'THAO TÁC'),
                    ),
                ),
                h('tbody', {id: 'memberList'},
                    h('tr', {className: 'empty-row'},
                        h('td', {colSpan: 6, className: 'empty-state'}, 'Đang tải người dùng…'),
                    ),
                ),
            ),
        ),
    );
}

export function AddUserDialog() {
    return h('dialog', {className: 'provision-dialog user-modal-dialog', id: 'addUserDialog', key: 'add-user'},
        h('form', {method: 'dialog', className: 'provision-card', id: 'inviteForm'},
            h('div', {className: 'dialog-head'},
                h('div', null,
                    h('p', {className: 'dialog-kicker'}, 'Quản trị người dùng'),
                    h('h2', null, 'Thêm người dùng mới'),
                ),
                closeButton('addUserDialog'),
            ),
            h('div', {className: 'user-modal-body'},
                field('Cách thêm người dùng', h('select', {id: 'inviteMode'}, option('account', 'Tạo tài khoản'), option('invite', 'Mời qua email'))),
                h('div', {id: 'accountUserFields'},
                    field('Tên tài khoản', h('input', {id: 'inviteUsername', type: 'text', minLength: 3, maxLength: 128, required: true, placeholder: 'nguyen.van.a'})),
                    field('Họ và tên', h('input', {id: 'inviteDisplayName', type: 'text', maxLength: 160, placeholder: 'Nguyễn Văn A'})),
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
                field('Vai trò', h('select', {id: 'inviteRole'}, option('viewer', 'Người xem'), option('member', 'Điều phối viên (Thành viên)'), option('admin', 'Quản trị viên'))),
                h('p', {className: 'form-message', id: 'inviteMessage', hidden: true}),
            ),
            h('div', {className: 'provision-actions'},
                h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'addUserDialog'}, 'Hủy'),
                h('button', {className: 'primary-button', id: 'submitInviteButton', type: 'submit'}, 'Thực hiện'),
            ),
        ),
    );
}

export function EditUserDialog() {
    return h('dialog', {className: 'provision-dialog user-modal-dialog', id: 'editUserDialog', key: 'edit-user'},
        h('form', {method: 'dialog', className: 'provision-card', id: 'editUserForm'},
            h('div', {className: 'dialog-head'},
                h('div', null,
                    h('p', {className: 'dialog-kicker'}, 'Cập nhật quyền'),
                    h('h2', {id: 'editUserTitle'}, 'Chỉnh sửa người dùng'),
                ),
                closeButton('editUserDialog'),
            ),
            h('div', {className: 'user-modal-body'},
                h('p', {className: 'edit-user-target', id: 'editUserTarget'}, '—'),
                field('Vai trò', h('select', {id: 'editMemberRoleSelect', className: 'manage-select'},
                    option('viewer', 'Người xem'),
                    option('member', 'Điều phối viên (Thành viên)'),
                    option('admin', 'Quản trị viên'),
                )),
                h('label', {className: 'sudo-toggle-modal'},
                    h('input', {type: 'checkbox', id: 'editMemberSudoCheckbox', 'aria-label': 'Cho phép shell đặc quyền'}),
                    h('span', null, ' Cho phép mở Shell đặc quyền (sudo)'),
                ),
                h('p', {className: 'provision-error', id: 'editMemberError', hidden: true}),
            ),
            h('div', {className: 'provision-actions'},
                h('button', {className: 'secondary-button', type: 'button', 'data-close-dialog': 'editUserDialog'}, 'Đóng'),
                h('button', {className: 'primary-button', id: 'saveEditUserBtn', type: 'button'}, 'Lưu thay đổi'),
            ),
        ),
    );
}

export function UsersPage() {
    return h('section', {className: 'dashboard-view user-admin-view', 'data-view-panel': 'users', hidden: true},
        h(UserAdministrationHeader),
        h(UserTableToolbar),
        h(UserTable),
        h('div', {className: 'pending-invitations-card', id: 'pendingSection', hidden: true},
            h('div', {className: 'pending-list', id: 'pendingList'}),
        ),
    );
}
