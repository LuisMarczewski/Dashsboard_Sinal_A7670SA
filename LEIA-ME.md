# Monitor MQTT — Guia Rápido Windows

## O que você precisa instalar (só uma vez)

1. **Python** → https://python.org/downloads
   - Durante a instalação, marque ✅ "Add Python to PATH"

2. **ngrok** → https://ngrok.com/download
   - Crie uma conta gratuita em ngrok.com
   - Anote o seu token de autenticação

---

## Como configurar (só uma vez)

Abra o arquivo `app.py` em qualquer editor (Bloco de Notas serve):

Procure estas linhas no topo e edite:
```python
MQTT_BROKER = "localhost"         ← deixe assim (Mosquitto roda no seu PC)
MQTT_TOPIC  = "medidor/modulo1/status"  ← mude para o seu tópico real
```

---

## Como rodar

1. Clique duas vezes em **INICIAR.bat**
2. O dashboard abre automaticamente em http://localhost:5000
3. Deixe a janela preta aberta o fim de semana todo

---

## Como acessar de fora de casa (ngrok)

Abra um segundo terminal (cmd) e rode:

```
ngrok config add-authtoken SEU_TOKEN_AQUI
ngrok http 5000
```

O ngrok vai mostrar uma URL tipo:
```
Forwarding  https://abc123.ngrok-free.app -> http://localhost:5000
```

Essa URL funciona de qualquer lugar — salve no celular!

> ⚠️  No plano gratuito do ngrok a URL muda toda vez que você reinicia.
> Para URL fixa, use o plano pago ou alternativas como Tailscale (gratuito).

---

## Campos do seu JSON mapeados

| Campo JSON       | O que é                        |
|-----------------|-------------------------------|
| signal_quality  | Qualidade em % (0-100)        |
| signal_rssi     | Intensidade em dBm (-120~0)   |
| rssi            | CSQ bruto (0-31)              |
| net_tech        | Tecnologia (LTE, GSM...)      |
| uptime          | Segundos ligado               |
| chip_id         | Identificador do módulo       |

---

## Interpretação dos valores

**signal_quality (%):**
- ≥ 70% → Excelente 🟢
- 40–69% → Boa 🔵
- 20–39% → Regular 🟡
- < 20% → Fraca 🔴

**signal_rssi (dBm):**
- ≥ -75 → Excelente
- -75 a -85 → Boa
- -85 a -95 → Regular
- < -95 → Fraca
