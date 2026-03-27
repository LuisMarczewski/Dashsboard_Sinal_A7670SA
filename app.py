import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from flask import Flask, jsonify, render_template, request
import paho.mqtt.client as mqtt

app = Flask(__name__)

# ═══════════════════════════════════════════════════
#  ⚙️  CONFIGURAÇÕES — edite aqui antes de rodar
# ═══════════════════════════════════════════════════
MQTT_BROKER    = "localhost"          # Mosquitto roda no próprio PC
MQTT_PORT      = 1883
MQTT_TOPIC     = "medidor/modulo1/status"  # mesmo tópico do ESP32
MQTT_CLIENT_ID = "monitor_pc"
MQTT_USER      = ""                   # deixe vazio se não usar autenticação
MQTT_PASS      = ""

DB_PATH            = "monitor.db"
TIMEOUT_OFFLINE_MIN = 15  # minutos sem mensagem → considera offline
# ═══════════════════════════════════════════════════

# ── BANCO DE DADOS ──────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS leituras (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp      TEXT NOT NULL,
            uptime         INTEGER,
            chip_id        TEXT,
            rssi_raw       INTEGER,
            signal_rssi    REAL,
            signal_quality INTEGER,
            net_tech       TEXT,
            raw            TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS eventos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            tipo      TEXT,
            descricao TEXT
        )
    """)
    conn.commit()
    conn.close()

def salvar_leitura(d, raw):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO leituras
            (timestamp, uptime, chip_id, rssi_raw, signal_rssi, signal_quality, net_tech, raw)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(),
        d.get("uptime"),
        d.get("chip_id"),
        d.get("rssi"),           # rssi bruto (CSQ 0-31)
        d.get("signal_rssi"),    # dBm real
        d.get("signal_quality"), # 0-100%
        d.get("net_tech"),
        raw
    ))
    conn.commit()
    conn.close()

def salvar_evento(tipo, descricao):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO eventos (timestamp, tipo, descricao) VALUES (?, ?, ?)",
              (datetime.now().isoformat(), tipo, descricao))
    conn.commit()
    conn.close()

# ── ESTADO GLOBAL ───────────────────────────────────
estado = {
    "ultima_mensagem": None,
    "total_mensagens": 0,
    "online": False,
    "ultima_leitura": {}
}

# ── MQTT ────────────────────────────────────────────
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        client.subscribe(MQTT_TOPIC)
        print(f"[MQTT] Conectado. Inscrito em: {MQTT_TOPIC}")
        salvar_evento("conexao", f"Conectado ao broker {MQTT_BROKER}:{MQTT_PORT}")
    else:
        print(f"[MQTT] Falha na conexão, rc={rc}")
        salvar_evento("erro", f"Falha na conexão MQTT rc={rc}")

def on_disconnect(client, userdata, rc):
    estado["online"] = False
    print(f"[MQTT] Desconectado rc={rc}")
    salvar_evento("desconexao", f"Desconectado do broker (rc={rc})")

def on_message(client, userdata, msg):
    raw = msg.payload.decode("utf-8", errors="replace")
    print(f"[MQTT] ← {raw}")

    try:
        dados = json.loads(raw)
    except json.JSONDecodeError:
        dados = {}

    estado["ultima_mensagem"] = datetime.now()
    estado["total_mensagens"] += 1
    estado["online"] = True
    estado["ultima_leitura"] = dados

    salvar_leitura(dados, raw)

# ── WATCHDOG ─────────────────────────────────────────
def watchdog():
    while True:
        time.sleep(60)
        if estado["ultima_mensagem"]:
            delta = datetime.now() - estado["ultima_mensagem"]
            if delta > timedelta(minutes=TIMEOUT_OFFLINE_MIN) and estado["online"]:
                estado["online"] = False
                mins = int(delta.total_seconds() // 60)
                msg = f"Módulo offline há {mins} min (chip: {estado['ultima_leitura'].get('chip_id','?')})"
                print(f"[WATCHDOG] ⚠ {msg}")
                salvar_evento("alerta", msg)

# ── ROTAS API ────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/status")
def api_status():
    ultima = estado["ultima_mensagem"]
    return jsonify({
        "online":          estado["online"],
        "total_mensagens": estado["total_mensagens"],
        "ultima_mensagem": ultima.isoformat() if ultima else None,
        "ultima_leitura":  estado["ultima_leitura"],
        "topico":          MQTT_TOPIC,
        "broker":          MQTT_BROKER,
    })

@app.route("/api/historico")
def api_historico():
    horas  = request.args.get("horas",  24,  type=int)
    limite = request.args.get("limite", 600, type=int)
    desde  = (datetime.now() - timedelta(hours=horas)).isoformat()

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT timestamp, rssi_raw, signal_rssi, signal_quality, net_tech, uptime
        FROM leituras
        WHERE timestamp >= ?
        ORDER BY timestamp ASC
        LIMIT ?
    """, (desde, limite))
    rows = c.fetchall()
    conn.close()

    return jsonify([{
        "timestamp":      r[0],
        "rssi_raw":       r[1],
        "signal_rssi":    r[2],
        "signal_quality": r[3],
        "net_tech":       r[4],
        "uptime":         r[5],
    } for r in rows])

@app.route("/api/estatisticas")
def api_estatisticas():
    horas = request.args.get("horas", 24, type=int)
    desde = (datetime.now() - timedelta(hours=horas)).isoformat()

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT
            COUNT(*)              as total,
            AVG(signal_rssi)      as rssi_medio,
            MIN(signal_rssi)      as rssi_min,
            MAX(signal_rssi)      as rssi_max,
            AVG(signal_quality)   as qual_media,
            MIN(signal_quality)   as qual_min,
            MAX(signal_quality)   as qual_max
        FROM leituras
        WHERE timestamp >= ?
    """, (desde,))
    r = c.fetchone()

    # detecta gaps (quedas)
    c.execute("SELECT timestamp FROM leituras WHERE timestamp >= ? ORDER BY timestamp ASC", (desde,))
    tss = [row[0] for row in c.fetchall()]
    conn.close()

    gaps = sum(
        1 for i in range(1, len(tss))
        if (datetime.fromisoformat(tss[i]) - datetime.fromisoformat(tss[i-1])).total_seconds()
           > TIMEOUT_OFFLINE_MIN * 60
    )

    return jsonify({
        "total_leituras":    r[0] or 0,
        "rssi_medio":        round(r[1], 1) if r[1] else None,
        "rssi_min":          round(r[2], 1) if r[2] else None,
        "rssi_max":          round(r[3], 1) if r[3] else None,
        "qual_media":        round(r[4], 1) if r[4] else None,
        "qual_min":          r[5],
        "qual_max":          r[6],
        "quedas_detectadas": gaps,
        "periodo_horas":     horas,
    })

@app.route("/api/eventos")
def api_eventos():
    limite = request.args.get("limite", 50, type=int)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT timestamp, tipo, descricao FROM eventos ORDER BY timestamp DESC LIMIT ?", (limite,))
    rows = c.fetchall()
    conn.close()
    return jsonify([{"timestamp": r[0], "tipo": r[1], "descricao": r[2]} for r in rows])

# ── INICIALIZAÇÃO ────────────────────────────────────
def iniciar_mqtt():
    client = mqtt.Client(client_id=MQTT_CLIENT_ID)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect    = on_connect
    client.on_disconnect = on_disconnect
    client.on_message    = on_message

    while True:
        try:
            print(f"[MQTT] Conectando em {MQTT_BROKER}:{MQTT_PORT}...")
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_forever()
        except Exception as e:
            print(f"[MQTT] Erro: {e} — reconectando em 10s...")
            salvar_evento("erro", f"Falha de conexão: {e}")
            time.sleep(10)

if __name__ == "__main__":
    init_db()
    salvar_evento("inicio", "Monitor iniciado")

    threading.Thread(target=iniciar_mqtt, daemon=True).start()
    threading.Thread(target=watchdog,     daemon=True).start()

    print("=" * 52)
    print("  Monitor MQTT rodando!")
    print(f"  Acesse: http://localhost:5000")
    print(f"  Broker: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"  Tópico: {MQTT_TOPIC}")
    print("=" * 52)

    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
