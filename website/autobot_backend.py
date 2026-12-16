"""
AutoBot Dashboard Backend
- Hosts the HTML dashboard over HTTPS (Required for Laptop Camera)
- Subscribes to MQTT topics (/imu/data, /cmd_vel, /odom)
"""
import os
import json
import time
import threading
import subprocess
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import paho.mqtt.client as mqtt

MQTT_BROKER = "127.0.0.1"       
MQTT_PORT   = 1883
MQTT_TOPICS = {
    "imu":     "/imu/data",
    "cmd_vel": "/cmd_vel",
    "odom":    "/odom",
    "eta":     "/autobot/eta",
    "stop":    "/autobot/stop",
}
FLASK_PORT = 5050

state = {
    "imu": { "or_x": 0.0, "or_y": 0.0, "or_z": 0.0, "or_w": 0.0, "ang_z": 0.0, "lin_x": 0.0 },
    "cmd_vel": { "linear_x": 0.0, "angular_z": 0.0 },
    "odom": {
        "position": {"x": 0.0, "y": 0.0, "z": 0.0},
        "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
    },
    "eta": {"seconds": 0, "method": "N/A"},
    "mqtt_connected": False,
}

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        state["mqtt_connected"] = True
        print("[MQTT] Connected to broker")
        for topic in MQTT_TOPICS.values():
            client.subscribe(topic)

def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        topic = msg.topic

        if topic == MQTT_TOPICS["imu"]:
            o = payload.get("orientation", {})
            a = payload.get("angular_velocity", {})
            state["imu"].update({
                "or_x": round(o.get("x", 0), 3), "or_y": round(o.get("y", 0), 3),
                "or_z": round(o.get("z", 0), 3), "or_w": round(o.get("w", 0), 3),
                "ang_z": round(a.get("z", 0), 3)
            })
        elif topic == MQTT_TOPICS["cmd_vel"]:
            state["cmd_vel"].update({
                "linear_x":  round(payload.get("linear", {}).get("x", 0), 3),
                "angular_z": round(payload.get("angular", {}).get("z", 0), 3),
            })
        elif topic == MQTT_TOPICS["odom"]:
            pose = payload.get("pose", {})
            pos = pose.get("position", {})
            ori = pose.get("orientation", {})
            state["odom"]["position"].update({
                "x": pos.get("x", 0.0), "y": pos.get("y", 0.0), "z": pos.get("z", 0.0)
            })
            state["odom"]["orientation"].update({
                "x": ori.get("x", 0.0), "y": ori.get("y", 0.0), "z": ori.get("z", 0.0), "w": ori.get("w", 1.0)
            })
    except Exception as e:
        pass

mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message

def start_mqtt():
    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_forever()
    except Exception:
        print("[MQTT] Connection error")

app = Flask(__name__, static_folder=".")
CORS(app)

@app.route("/api/status")
def api_status():
    return jsonify(state)

@app.route("/api/play_bag", methods=["POST"])
def api_play_bag():
    task = request.json.get("task")
    bag_paths = {
        1: "/home/rbcnvamsi/Desktop/pbl/task_21_path",
        2: "/home/rbcnvamsi/Desktop/pbl/task_24_path"
    }
    target_bag = bag_paths.get(task)
    if not target_bag: return jsonify({"error": "Invalid task"}), 400

    try:
        subprocess.run(["pkill", "-f", "ros2 bag play"], check=False)
        time.sleep(0.5) 
        command = f"source ~/.bashrc && source /opt/ros/jazzy/setup.bash && ros2 bag play {target_bag} --remap /cmd_vel:=/cmd_vel --disable-keyboard-controls"
        subprocess.Popen(command, shell=True, executable='/bin/bash')
        return jsonify({"status": f"Task {task} bag started!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/stop", methods=["POST"])
def api_stop():
    try:
        subprocess.run(["pkill", "-f", "ros2 bag play"], check=False)
        brake_cmd = "source /opt/ros/jazzy/setup.bash && ros2 topic pub --once /cmd_vel_corrected geometry_msgs/msg/Twist '{linear: {x: 0.0, y: 0.0, z: 0.0}, angular: {x: 0.0, y: 0.0, z: 0.0}}'"
        subprocess.Popen(brake_cmd, shell=True, executable='/bin/bash')
        return jsonify({"status": "🚨 STOPPED!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/")
def serve_dashboard():
    return send_from_directory(".", "autobot_dashboard.html")

if __name__ == "__main__":
    mqtt_thread = threading.Thread(target=start_mqtt, daemon=True)
    mqtt_thread.start()
    print("=" * 50)
    print("  AutoBot Backend Active")
    print(f"  Access via: https://<Raspberry_Pi_IP>:{FLASK_PORT}")
    print("  * YOU MUST USE HTTPS FOR CAMERA TO WORK *")
    print("=" * 50)
    # ssl_context='adhoc' forces HTTPS, solving the camera permission block
    app.run(host="0.0.0.0", port=FLASK_PORT, ssl_context='adhoc', debug=False)