(function () {
    'use strict';

    // 1. 6-Box OTP input handler (auto-focus, backspace, paste, sync hidden field)
    const otpGrid = document.querySelector('[data-otp-grid]');
    const otpHidden = document.querySelector('[data-otp-hidden]');
    if (otpGrid && otpHidden) {
        const boxes = Array.from(otpGrid.querySelectorAll('.tb-otp-box'));

        function syncHidden() {
            otpHidden.value = boxes.map(function (b) {
                return b.value;
            }).join('');
        }

        // Prefill boxes if hidden field already has a value (e.g. after server error)
        if (otpHidden.value) {
            const digits = otpHidden.value.replace(/\D/g, '').slice(0, 6);
            boxes.forEach(function (box, idx) {
                box.value = digits[idx] || '';
            });
        }

        boxes.forEach(function (box, index) {
            box.addEventListener('input', function () {
                const digit = box.value.replace(/\D/g, '').slice(-1);
                box.value = digit;
                syncHidden();
                if (digit && index < boxes.length - 1) {
                    boxes[index + 1].focus();
                }
            });

            box.addEventListener('keydown', function (event) {
                if (event.key === 'Backspace' && !box.value && index > 0) {
                    boxes[index - 1].value = '';
                    boxes[index - 1].focus();
                    syncHidden();
                }
            });

            box.addEventListener('paste', function (event) {
                event.preventDefault();
                const pasted = (event.clipboardData || window.clipboardData)
                    .getData('text')
                    .replace(/\D/g, '')
                    .slice(0, 6);
                if (!pasted) {
                    return;
                }
                boxes.forEach(function (b, idx) {
                    b.value = pasted[idx] || '';
                });
                syncHidden();
                const focusIndex = Math.min(pasted.length, boxes.length - 1);
                boxes[focusIndex].focus();
            });
        });

        const parentForm = otpHidden.closest('form');
        if (parentForm) {
            parentForm.addEventListener('submit', syncHidden);
        }
    }

    // 2. OTP Expiry Countdown (10 minutes default)
    const expiryEl = document.getElementById('otpExpiryTimer');
    if (expiryEl) {
        let remaining = parseInt(expiryEl.getAttribute('data-seconds') || '600', 10);
        const badgeEl = expiryEl.closest('.tb-countdown-badge');

        function renderExpiry() {
            if (remaining <= 0) {
                expiryEl.textContent = 'Expired';
                if (badgeEl) {
                    badgeEl.classList.add('expired');
                }
                return;
            }
            const mins = String(Math.floor(remaining / 60)).padStart(2, '0');
            const secs = String(remaining % 60).padStart(2, '0');
            expiryEl.textContent = mins + ':' + secs;
        }

        renderExpiry();
        const expiryInterval = setInterval(function () {
            if (remaining <= 0) {
                clearInterval(expiryInterval);
                return;
            }
            remaining -= 1;
            renderExpiry();
        }, 1000);
    }

    // 3. Resend OTP 45s Cooldown
    const resendBtn = document.getElementById('resendOtpBtn');
    if (resendBtn) {
        let cooldown = parseInt(resendBtn.getAttribute('data-cooldown') || '45', 10);

        function renderResend() {
            if (cooldown <= 0) {
                resendBtn.disabled = false;
                resendBtn.innerHTML = '<i class="bi bi-arrow-clockwise me-1"></i>Resend OTP';
                return;
            }
            resendBtn.disabled = true;
            resendBtn.innerHTML = '<i class="bi bi-clock me-1"></i>Resend OTP (' + cooldown + 's)';
        }

        renderResend();
        const resendInterval = setInterval(function () {
            if (cooldown <= 0) {
                clearInterval(resendInterval);
                return;
            }
            cooldown -= 1;
            renderResend();
        }, 1000);
    }

    // 4. Live Password Strength Meter, Rules Checklist & Match Indicator
    const newPwInput = document.querySelector('[data-strength-input]');
    const confirmPwInput = document.querySelector('[data-match-input]');
    const strengthFill = document.getElementById('pwStrengthFill');
    const strengthLabel = document.getElementById('pwStrengthLabel');
    const matchIndicator = document.getElementById('pwMatchIndicator');

    function updateRule(ruleName, passed) {
        const el = document.querySelector('[data-rule="' + ruleName + '"]');
        if (!el) {
            return;
        }
        el.classList.toggle('valid', passed);
        const icon = el.querySelector('i');
        if (icon) {
            icon.className = passed ? 'bi bi-check-circle-fill' : 'bi bi-circle';
        }
    }

    function updateMatch() {
        if (!newPwInput || !confirmPwInput || !matchIndicator) {
            return;
        }
        const pw1 = newPwInput.value;
        const pw2 = confirmPwInput.value;
        if (!pw2) {
            matchIndicator.innerHTML = '';
            return;
        }
        if (pw1 === pw2) {
            matchIndicator.className = 'tb-match-indicator text-success';
            matchIndicator.innerHTML = '<i class="bi bi-check-circle-fill"></i><span>Passwords match</span>';
        } else {
            matchIndicator.className = 'tb-match-indicator text-danger';
            matchIndicator.innerHTML = '<i class="bi bi-x-circle-fill"></i><span>Passwords do not match</span>';
        }
    }

    if (newPwInput && strengthFill && strengthLabel) {
        newPwInput.addEventListener('input', function () {
            const val = newPwInput.value;
            const checks = {
                length: val.length >= 8,
                upper: /[A-Z]/.test(val),
                lower: /[a-z]/.test(val),
                number: /[0-9]/.test(val),
                special: /[^A-Za-z0-9]/.test(val),
            };
            Object.keys(checks).forEach(function (k) {
                updateRule(k, checks[k]);
            });

            const score = Object.values(checks).filter(Boolean).length;
            const states = [
                { pct: '0%', color: '#e2e8f0', text: 'Enter password' },
                { pct: '25%', color: '#dc3545', text: 'Weak' },
                { pct: '50%', color: '#fd7e14', text: 'Fair' },
                { pct: '75%', color: '#ffc107', text: 'Good' },
                { pct: '90%', color: '#20c997', text: 'Strong' },
                { pct: '100%', color: '#16a34a', text: 'Very Strong' },
            ];
            const state = val ? states[score] : states[0];
            strengthFill.style.width = state.pct;
            strengthFill.style.backgroundColor = state.color;
            strengthLabel.textContent = state.text;
            updateMatch();
        });
    }

    if (confirmPwInput) {
        confirmPwInput.addEventListener('input', updateMatch);
    }

    // 5. Loading spinner on submit
    document.querySelectorAll('form[data-spinner-form]').forEach(function (form) {
        form.addEventListener('submit', function () {
            const btn = form.querySelector('[data-submit-btn]');
            if (btn) {
                btn.disabled = true;
                btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span><span>Processing...</span>';
            }
        });
    });
})();
