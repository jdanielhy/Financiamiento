from flask import Blueprint, render_template, send_from_directory
from utils.security import login_required

core_bp = Blueprint('core', __name__)

@core_bp.route('/')
@login_required
def index():
    return render_template('index.html')

@core_bp.route('/resumen')
@core_bp.route('/financiamientos')
@core_bp.route('/beneficiarios')
@core_bp.route('/solicitudes')
@core_bp.route('/pagos')
@core_bp.route('/motores')
@core_bp.route('/recuperacion')
@core_bp.route('/logs')
@core_bp.route('/usuarios')
@login_required
def spa_routes(**kwargs):
    return render_template('index.html')
