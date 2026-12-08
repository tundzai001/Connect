const authLoading = document.createElement('output');
authLoading.id = 'auth-loading';
authLoading.textContent = 'Đang mở không gian điều khiển…';
authLoading.setAttribute('aria-live', 'polite');
document.currentScript.before(authLoading);
