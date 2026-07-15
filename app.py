import random
import string

from flask import Flask, render_template
from flask_socketio import SocketIO, join_room as sio_join_room, leave_room as sio_leave_room, emit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'llave'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

C = [
    [1, 1, 0],   # Horizontal
    [1, 0, 1],   # Vertical
    [0, 1, 1],   # Profundidad
    [1, 0, 0],   # Diagonal frontal 1
    [1, -1, 0],  # Diagonal frontal 2
    [0, 0, 1],   # Diagonal vertical 1
    [-1, 0, 1],  # Diagonal vertical 2
    [0, 1, 0],   # Diagonal horizontal 1
    [0, 1, -1],  # Diagonal horizontal 2
    [0, -1, -1], # Diagonal cruzada 1
    [0, -1, 0],  # Diagonal cruzada 2
    [0, 0, -1],  # Diagonal cruzada 3
    [0, 0, 0],   # Diagonal cruzada 4 
]
def nueva_matriz():
    return [[[0] * 4 for _ in range(4)] for _ in range(4)]
def revisar_linea(jugadas, z, y, x, c):
    tz, ty, tx = C[c]
    z1 = z if tz > 0 else -1
    y1 = y if ty > 0 else -1
    x1 = x if tx > 0 else -1
    s = 0
    celdas = []
    for i in range(4):
        cz = z if z1 >= 0 else (3 - i if tz else i)
        cy = y if y1 >= 0 else (3 - i if ty else i)
        cx = x if x1 >= 0 else (3 - i if tx else i)
        s += jugadas[cz][cy][cx]
        celdas.append((cz, cy, cx))
    if -4 < s < 4:
        return None
    return celdas
def revisar_ganador(jugadas, z, y, x):
    for c in range(13):
        celdas = revisar_linea(jugadas, z, y, x, c)
        if celdas:
            return celdas
    return None
rooms = {}
sid_to_room = {}
def gen_codigo():
    alfabeto = string.ascii_uppercase.replace('O', '').replace('I', '') + string.digits.replace('0', '').replace('1', '')
    while True:
        code = ''.join(random.choices(alfabeto, k=5))
        if code not in rooms:
            return code
def estado_publico(code):
    room = rooms[code]
    nombres = {}
    for sid, info in room['players'].items():
        nombres[info['index']] = info['name']
    return {
        'code': code,
        'jugadas': room['jugadas'],
        'turno': room['turno'],
        'ganador': room['ganador'],
        'celdas_ganadoras': room['celdas_ganadoras'],
        'jugadas_hechas': room['jugadas_hechas'],
        'nombres': nombres,
        'lleno': len(room['players']) == 2,
    }

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('crear_sala')
def crear_sala(data):
    nombre = (data or {}).get('nombre', '').strip()[:20] or 'Jugador 1'
    code = gen_codigo()
    sid = request_sid()
    rooms[code] = {
        'players': {sid: {'index': 0, 'name': nombre}},
        'order': [sid],
        'jugadas': nueva_matriz(),
        'turno': 0,
        'ganador': None,
        'celdas_ganadoras': None,
        'jugadas_hechas': 0,
    }
    sid_to_room[sid] = code
    sio_join_room(code)
    emit('sala_creada', {'code': code, 'player_index': 0})

@socketio.on('unirse_sala')
def unirse_sala(data):
    data = data or {}
    code = (data.get('code') or '').strip().upper()
    nombre = (data.get('nombre') or '').strip()[:20] or 'Jugador 2'
    sid = request_sid()
    room = rooms.get(code)
    if not room:
        emit('error_sala', {'mensaje': 'No existe sala con ese código.'})
        return
    if len(room['players']) >= 2:
        emit('error_sala', {'mensaje': 'Esa sala ya esta llena.'})
        return
    room['players'][sid] = {'index': 1, 'name': nombre}
    room['order'].append(sid)
    sid_to_room[sid] = code
    sio_join_room(code)
    emit('sala_unida', {'code': code, 'player_index': 1})
    socketio.emit('juego_iniciado', estado_publico(code), room=code)
@socketio.on('jugar')
def jugar(data):
    data = data or {}
    code = data.get('code')
    sid = request_sid()
    room = rooms.get(code)
    if not room or sid not in room['players']:
        emit('error_sala', {'mensaje': 'La sala ya no existe.'})
        return
    if len(room['players']) < 2:
        emit('error_sala', {'mensaje': 'Esperando el segundo jugador.'})
        return
    if room['ganador'] is not None:
        return

    mi_indice = room['players'][sid]['index']
    if mi_indice != room['turno']:
        emit('error_sala', {'mensaje': 'No es tu turno.'})
        return
    try:
        z, y, x = int(data['z']), int(data['y']), int(data['x'])
    except (KeyError, ValueError, TypeError):
        return
    if not (0 <= z < 4 and 0 <= y < 4 and 0 <= x < 4):
        return
    if room['jugadas'][z][y][x] != 0:
        emit('error_sala', {'mensaje': 'Esa casilla ya esta ocupada.'})
        return
    valor = -1 if mi_indice == 0 else 1
    room['jugadas'][z][y][x] = valor
    room['jugadas_hechas'] += 1
    celdas_ganadoras = revisar_ganador(room['jugadas'], z, y, x)
    if celdas_ganadoras:
        room['ganador'] = mi_indice
        room['celdas_ganadoras'] = celdas_ganadoras
    elif room['jugadas_hechas'] == 64:
        room['ganador'] = 'empate'
    else:
        room['turno'] = 1 - room['turno']
    socketio.emit('estado_actualizado', estado_publico(code), room=code)

@socketio.on('reiniciar')
def reiniciar(data):
    data = data or {}
    code = data.get('code')
    room = rooms.get(code)
    if not room:
        return
    room['jugadas'] = nueva_matriz()
    room['turno'] = 0
    room['ganador'] = None
    room['celdas_ganadoras'] = None
    room['jugadas_hechas'] = 0
    socketio.emit('estado_actualizado', estado_publico(code), room=code)

@socketio.on('disconnect')
def disconnect():
    sid = request_sid()
    code = sid_to_room.pop(sid, None)
    if not code or code not in rooms:
        return
    room = rooms[code]
    room['players'].pop(sid, None)
    if sid in room['order']:
        room['order'].remove(sid)
    if not room['players']:
        rooms.pop(code, None)
    else:
        socketio.emit('rival_desconectado', {}, room=code)

def request_sid():
    from flask import request
    return request.sid


