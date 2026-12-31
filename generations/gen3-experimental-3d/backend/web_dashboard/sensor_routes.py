"""Routes for the head sensors. They read only and never touch the motor connection."""
from flask import jsonify, request

from surge_control.sensors import WIFI, SensorLink, list_boards


def register(app, folder, simulated):
    link = app.config['SENSORS'] = SensorLink(folder, simulated)

    @app.get('/api/sensors')
    def sensors_state():
        return jsonify(link.snapshot())

    @app.get('/api/sensors/ports')
    def sensors_ports():
        return jsonify(ports=list_boards())

    @app.post('/api/sensors/connect')
    def sensors_connect():
        port = (request.get_json(silent=True) or {}).get('port')
        # On USB only XIAO boards are offered, so the motor transmitter cannot be opened by mistake.
        if port != WIFI and port not in link.sources and port not in [b['device'] for b in list_boards()]:
            raise ValueError('Choose a sensor board from the list')
        link.connect(port)
        return jsonify(success=True), 202

    @app.post('/api/sensors/disconnect')
    def sensors_disconnect():
        link.disconnect()
        return jsonify(success=True)

    @app.post('/api/sensors/straight')
    def sensors_straight():
        link.set_straight()
        return jsonify(success=True)

    @app.post('/api/sensors/record')
    def sensors_record():
        if (request.get_json(silent=True) or {}).get('on') is True:
            return jsonify(file=link.start_recording())
        link.stop_recording()
        return jsonify(success=True)
