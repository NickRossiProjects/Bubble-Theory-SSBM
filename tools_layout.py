"""Print a candidate Melee Unlocked layout for review. Requires GNU nm on PATH."""
import hashlib
from pathlib import Path
import subprocess
import sys

SYMBOLS = ('state_machine', 'gm_80479D58', 'mu_online', 'game_camera', 'player_slots',
           'stage_info', 'HSD_GObjPLinkHead', 'groundCollVtx', 'groundCollLine', 'p_ftCommonData')


def layout(dll):
    result = {}
    for line in subprocess.check_output(['nm', str(dll)], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in SYMBOLS and fields[1] in ('b', 'B'):
            value = int(fields[0], 16)
            if not 0x82800000 <= value < 0x84000000 or fields[2] in result:
                raise ValueError(line)
            result[fields[2]] = value
    if set(result) != set(SYMBOLS):
        raise ValueError(f'Missing symbols: {set(SYMBOLS) - set(result)}')
    return result


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        path = Path(arg)
        addresses = layout(path)
        print("    '" + hashlib.sha256(path.read_bytes()).hexdigest() + "': {")
        for key in SYMBOLS:
            print(f"        '{key}': 0x{addresses[key]:08X},")
        print('    },')
