import glob
import subprocess


def get_tty_by_serial(serial):
    for dev in get_tty_device_list():
        if dev['serial'] == serial:
            return dev['path']

    return None


def get_tty_device_list():
    devices = sorted(glob.glob('/dev/tty*'))

    if not devices:
        return []

    device_list = []

    for dev_path in devices:
        try:
            result = subprocess.run(
                ['/bin/udevadm', 'info', f'--name={dev_path}'],
                capture_output=True,
                text=True,
                check=True,
            )

            serial = "Unknown"
            for line in result.stdout.splitlines():
                if "ID_SERIAL_SHORT=" in line:
                    serial = line.split('=')[1]
                    break

            if serial != "Unknown":
                device_list.append({'path': dev_path, 'serial': serial})

        except subprocess.CalledProcessError:
            pass
    return device_list


def display_device_list():
    devices = sorted(glob.glob('/dev/tty*'))

    if not devices:
        print("No /dev/ttyACM devices found.")
        return

    print(f"{'Device Path':<15} {'Serial Number'}")
    print("-" * 45)

    device_list = []

    for dev_path in devices:
        try:
            result = subprocess.run(
                ['/bin/udevadm', 'info', f'--name={dev_path}'],
                capture_output=True,
                text=True,
                check=True,
            )

            serial = "Unknown"
            for line in result.stdout.splitlines():
                if "ID_SERIAL_SHORT=" in line:
                    serial = line.split('=')[1]
                    break

            if serial != "Unknown":
                print(f"{dev_path:<15} {serial}")
                device_list.append({'path': dev_path, 'serial': serial})

        except subprocess.CalledProcessError:
            print(f"{dev_path:<15} Error: Could not retrieve info")


if __name__ == "__main__":
    acm_devices = get_tty_device_list()
