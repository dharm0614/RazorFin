"""HTML pages for in-browser password reset (email link → Railway API)."""

from __future__ import annotations

import html


def get_reset_password_html(token: str) -> str:
    safe_token = html.escape(token, quote=True)
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Reset Password — RazorFin</title>
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{
                background: #0A0A0F;
                color: #FFFFFF;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 24px;
            }}
            .container {{ max-width: 400px; width: 100%; }}
            .logo {{
                font-size: 28px;
                font-weight: 800;
                color: #00D26A;
                text-align: center;
                margin-bottom: 32px;
            }}
            .card {{
                background: #141420;
                border-radius: 16px;
                border: 1px solid #1E1E2E;
                padding: 32px;
            }}
            h1 {{
                font-size: 22px;
                font-weight: 700;
                margin-bottom: 8px;
                text-align: center;
            }}
            p {{
                color: #8B8FA8;
                font-size: 14px;
                text-align: center;
                margin-bottom: 24px;
                line-height: 1.6;
            }}
            label {{
                display: block;
                font-size: 13px;
                font-weight: 600;
                color: #D1D5DB;
                margin-bottom: 8px;
            }}
            input {{
                width: 100%;
                background: #0A0A0F;
                border: 1px solid #2A2A3A;
                border-radius: 10px;
                padding: 14px 16px;
                color: #FFFFFF;
                font-size: 15px;
                margin-bottom: 16px;
                outline: none;
            }}
            input:focus {{ border-color: #00D26A; }}
            button {{
                width: 100%;
                background: #00D26A;
                color: #000000;
                font-size: 16px;
                font-weight: 700;
                padding: 16px;
                border-radius: 12px;
                border: none;
                cursor: pointer;
                margin-top: 8px;
            }}
            button:disabled {{ opacity: 0.5; cursor: not-allowed; }}
            .error {{
                background: #1A0A0A;
                border: 1px solid #FF4444;
                border-radius: 8px;
                padding: 12px;
                color: #FF4444;
                font-size: 13px;
                margin-bottom: 16px;
                display: none;
            }}
            .success {{
                text-align: center;
                display: none;
            }}
            .success .check {{
                width: 64px;
                height: 64px;
                background: #0D2B1A;
                border-radius: 32px;
                display: flex;
                align-items: center;
                justify-content: center;
                margin: 0 auto 16px;
                border: 2px solid #00D26A;
            }}
            .open-btn {{
                display: inline-block;
                background: #00D26A;
                color: #000000;
                font-size: 16px;
                font-weight: 700;
                padding: 16px 32px;
                border-radius: 12px;
                text-decoration: none;
                margin-top: 16px;
                width: 100%;
                text-align: center;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="logo">RazorFin</div>
            <div class="card">
                <div id="formSection">
                    <h1>Reset Password</h1>
                    <p>Enter your new password below.</p>
                    <div class="error" id="errorMsg"></div>
                    <label>New Password</label>
                    <input type="password" id="password" placeholder="Min 8 characters" />
                    <label>Confirm Password</label>
                    <input type="password" id="confirmPassword" placeholder="Confirm new password" />
                    <button id="submitBtn" onclick="resetPassword()">Update Password</button>
                </div>
                <div class="success" id="successSection">
                    <div class="check">
                        <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#00D26A" stroke-width="2.5">
                            <polyline points="20 6 9 17 4 12"></polyline>
                        </svg>
                    </div>
                    <h1>Password Updated</h1>
                    <p style="margin-top:8px;">Your password has been reset successfully. Open the app to sign in.</p>
                    <a href="razorfin://login" class="open-btn">Open RazorFin</a>
                </div>
            </div>
        </div>
        <script>
            async function resetPassword() {{
                const password = document.getElementById('password').value;
                const confirm = document.getElementById('confirmPassword').value;
                const errorMsg = document.getElementById('errorMsg');
                const submitBtn = document.getElementById('submitBtn');

                errorMsg.style.display = 'none';

                if (password.length < 8) {{
                    errorMsg.textContent = 'Password must be at least 8 characters.';
                    errorMsg.style.display = 'block';
                    return;
                }}

                if (password !== confirm) {{
                    errorMsg.textContent = 'Passwords do not match.';
                    errorMsg.style.display = 'block';
                    return;
                }}

                submitBtn.disabled = true;
                submitBtn.textContent = 'Updating...';

                try {{
                    const response = await fetch('/auth/reset-password', {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/json' }},
                        body: JSON.stringify({{ token: '{safe_token}', new_password: password }})
                    }});

                    const data = await response.json();

                    if (response.ok) {{
                        document.getElementById('formSection').style.display = 'none';
                        document.getElementById('successSection').style.display = 'block';

                        const isMobile = /iPhone|iPad|iPod/i.test(navigator.userAgent);
                        if (isMobile) {{
                            setTimeout(() => {{
                                window.location.href = 'razorfin://login';
                            }}, 1500);
                        }}
                    }} else {{
                        errorMsg.textContent = data.detail || 'Something went wrong. Please try again.';
                        errorMsg.style.display = 'block';
                        submitBtn.disabled = false;
                        submitBtn.textContent = 'Update Password';
                    }}
                }} catch (e) {{
                    errorMsg.textContent = 'Network error. Please try again.';
                    errorMsg.style.display = 'block';
                    submitBtn.disabled = false;
                    submitBtn.textContent = 'Update Password';
                }}
            }}
        </script>
    </body>
    </html>
    """
