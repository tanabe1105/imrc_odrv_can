import rclpy
from rclpy.node import Node

from imrc_messages.msg import OdrvInputVel
from imrc_messages.msg import BoolInt
from imrc_messages.srv import RequestedState
from std_msgs.msg import Float64

import struct
import can

from imrc_canabe.serial_resolver import get_tty_by_serial

class OdrvCanNode(Node):
    def __init__(self):
        super().__init__('odrv_can_node')
        self.get_logger().info("Starting OdrvCanNode...")

        self.declare_parameter('channel', '/dev/ttyACM0')
        # self.declare_parameter('serial_number', '206F30A03541') # canable 2
        self.declare_parameter('serial_number', '208E387C4856') # canable 3
        self.declare_parameter('bitrate', 1000000)
        self.declare_parameter('node_id', [0, 1])
        self.declare_parameter('poll_freq', 300)
        self.declare_parameter('enc_cnt_req_freq', 0)
        self.declare_parameter('enc_estimate_req_freq', 10)
        
        self.node_id = self.get_parameter('node_id').get_parameter_value().integer_array_value
        
        # ==== topic ====
        # ----pub ----
        # topicはplotしたいときがあるので、idごとに分けてpublishする
        self.h
        self.enc_pos = {}
        self.enc_vel = {}
        for node_id in self.node_id:
            
            if enc_estimate_req_freq > 0:
                self.enc_pos[node_id] = self.create_publisher(
                    Float64, 
                    f'odrv{node_id}/enc_pos', 
                    10
                )
                self.enc_vel[node_id] = self.create_publisher(
                    Float64, 
                    f'odrv{node_id}/enc_vel', 
                    10
                )
        
        # ---- sub ----
        self.input_vel = self.create_subscription(
            OdrvInputVel, 
            'input_vel', 
            self.input_vel_callback, 
            10
        )
        
        
        # ==== service ====
        self.requested_state = self.create_service(
            RequestedState, 
            'requested_state', 
            self.requested_state_callback
        )
        
        self.bus = None 
        
        self.create_bus()
        
        self.poll_timer = self.create_timer(
            1.0 / self.get_parameter("poll_freq").get_parameter_value().integer_value,
            self.recv_callback
        )
        
        enc_cnt_req_freq = self.get_parameter("enc_cnt_req_freq").get_parameter_value().integer_value
        if enc_cnt_req_freq > 0:
            self.encoder_request_timer = self.create_timer(
                1.0 / enc_cnt_req_freq,
                self.encoder_request_callback
            )
            
        enc_estimate_req_freq = self.get_parameter("enc_estimate_req_freq").get_parameter_value().integer_value
        if enc_estimate_req_freq > 0:
            self.encoder_estimate_timer = self.create_timer(
                1.0 / enc_estimate_req_freq,
                self.encoder_estimate_callback
            )
        
    def create_bus(self):
        serial_number = self.get_parameter('serial_number').get_parameter_value().string_value
        if serial_number:
            channel = get_tty_by_serial(serial_number)
            if channel is None:
                raise RuntimeError(
                    f'CAN adapter with serial "{serial_number}" was not found',
                )
        else:
            channel = self.get_parameter('channel').get_parameter_value().string_value
        
        bitrate = self.get_parameter('bitrate').get_parameter_value().integer_value
        
        self.bus = can.Bus(interface='slcan', channel=channel, bitrate=bitrate)
        
    # ==== モータの入力速度 ====
    def input_vel_callback(self, msg):
        arb_id = (msg.id << 5) | 0x00d
        turns_per_sec = msg.rpm / 60.0
        torque_ff = msg.torque_ff
        
        msg = can.Message(
            arbitration_id=arb_id,
            data=struct.pack("<ff", turns_per_sec, torque_ff),
            is_extended_id=False,
        )
        
        self.bus.send(msg)
        
    # ==== モータの状態をリクエスト ====
    def requested_state_callback(self, request, response):
        arb_id = (request.id << 5) | 0x007
        msg = can.Message(
            arbitration_id=arb_id,
            data=struct.pack("<I", request.state),
            is_extended_id=False,
        )       
        
        self.bus.send(msg)
        response.success = True
        response.message = "success"
        return response
    
    
    # ==== canバスからの受信 ====
    def recv_callback(self):
        if self.bus is None:
            return
        
        try:
            message = self.bus.recv(timeout=0.0)
        except Exception as error:
            self.get_logger().error(f"Error receiving CAN message: {error}")
            return

        if message is None:
            return
        
        if message.is_extended_id:
            raise ValueError('extended CAN frames are not supported')
        
        rx_node_id = message.arbitration_id >> 5
        cmd_id = message.arbitration_id & 0x1F

        if rx_node_id not in self.node_id:
            return
        
        if cmd_id == 0x001: # 生存信号
            
        elif cmd_id == 0x009: # エンコーダによる現在位置と速度の推定
            pos_estimate, vel_estimate = struct.unpack("<ff", message.data)
            self.enc_pos[rx_node_id].publish(Float64(data=pos_estimate))
            self.enc_vel[rx_node_id].publish(Float64(data=vel_estimate))
        elif cmd_id == 0x00A: # エンコーダの合計カウント
            shadow_count, count_in_cpr = struct.unpack('<ii', message.data)

    # ==== エンコーダの合計カウント ====
    def encoder_request_callback(self):
        for node_id in self.node_id:
            arb_id = (node_id << 5) | 0x00A
            msg = can.Message(
                arbitration_id=arb_id,
                is_extended_id=False,
                is_remote_frame=True
            )
            self.bus.send(msg)

    # ==== 現在速度の推定値 ====
    def encoder_estimate_callback(self):
        for node_id in self.node_id:
            arb_id = (node_id << 5) | 0x009
            msg = can.Message(
                arbitration_id=arb_id,
                is_extended_id=False,
                is_remote_frame=True
            )
            self.bus.send(msg)
        
        
    # ==== canバスとシリアルポートを破棄 ====
    def destroy_node(self):
        if self.bus is not None:
            self.bus.shutdown()
        serial_port = getattr(self.bus, 'serialPortOrig', None)
        if serial_port is not None:
            serial_port.close()
        return super().destroy_node()
        
def main(args=None):
    rclpy.init(args=args)
    node = OdrvCanNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()