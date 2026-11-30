from functools import wraps
from flask import abort
from flask_login import current_user, login_required


def role_required(role):
    def decorator(view_function):
        @wraps(view_function)
        @login_required
        def wrapped_view(*args, **kwargs):
            if current_user.role != role:
                abort(403)
            if role == "examiner" and current_user.status != "approved":
                abort(403)
            if role != "examiner" and current_user.status != "active":
                abort(403)

            return view_function(*args, **kwargs)

        return wrapped_view
    return decorator
