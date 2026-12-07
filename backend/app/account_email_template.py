"""HTML for Smart Sleep Sentinel account emails."""

from html import escape


def render_account_email(action: str, instructions: str, expiry_notice: str, link: str) -> str:
    action = escape(action)
    instructions = escape(instructions)
    expiry_notice = escape(expiry_notice)
    link = escape(link, quote=True)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{action} | Smart Sleep Sentinel</title>
</head>
<body style="margin:0;padding:0;background:#f7f9f7;color:#253e3c;font-family:Arial,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f7f9f7;">
    <tr><td align="center" style="padding:24px 12px;">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:540px;">
        <tr><td style="background:#153e43;border-radius:16px 16px 0 0;padding:18px 24px;">
          <table role="presentation" cellspacing="0" cellpadding="0">
            <tr>
              <td aria-hidden="true" align="center" width="36" height="36"
                  style="background:#214e48;border-radius:12px;color:#e8efdb;font-size:25px;line-height:36px;">&#9790;</td>
              <td style="padding-left:12px;color:#ffffff;font-size:17px;font-weight:bold;">Smart Sleep Sentinel</td>
            </tr>
          </table>
        </td></tr>
        <tr><td style="background:#ffffff;border:1px solid #e5eae5;border-top:0;border-radius:0 0 16px 16px;padding:26px 24px;">
          <h1 style="margin:0 0 14px;color:#253e3c;font-size:26px;line-height:1.25;">{action}</h1>
          <p style="margin:0 0 20px;color:#344d49;font-size:15px;line-height:1.65;">{instructions}</p>
          <table role="presentation" cellspacing="0" cellpadding="0">
            <tr><td style="background:#214e48;border-radius:10px;">
              <a href="{link}" style="display:inline-block;padding:13px 21px;color:#ffffff;font-size:15px;font-weight:bold;text-decoration:none;">{action}</a>
            </td></tr>
          </table>
          <p style="margin:20px 0 14px;padding:12px 14px;border-radius:9px;background:#eaf1ea;color:#344d49;font-size:14px;line-height:1.55;">{expiry_notice}</p>
          <p style="margin:0 0 4px;color:#344d49;font-size:13px;line-height:1.55;">If the button does not open, copy this address into your browser:</p>
          <p style="margin:0;font-size:12px;line-height:1.55;overflow-wrap:anywhere;word-break:break-all;">
            <a href="{link}" style="color:#214e48;text-decoration:underline;">{link}</a>
          </p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""
