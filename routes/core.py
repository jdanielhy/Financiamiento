from flask import Blueprint, render_template
from utils.security import login_required

core_bp = Blueprint('core', __name__)

@core_bp.route('/')
@login_required
def index():
    return render_template('index.html')
