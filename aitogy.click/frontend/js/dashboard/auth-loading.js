const authLoading = document.createElement('output');
authLoading.id = 'auth-loading';
authLoading.textContent = 'Đang kiểm tra phiên đăng nhập…';
document.currentScript.before(authLoading);
