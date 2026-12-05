"""Make copies of the demo-world furniture models without collision geometry.

Optional simulation workaround: slotcar robots can wedge against furniture that
sits close to a lane. Furniture stays visible; walls, doors, lifts and robots are
not touched, and robot-to-robot traffic is still handled by Open-RMF.

    ros2 run auction_house_ros clear_furniture      # create the overlay
    rm -r ~/.auction_house/models                   # undo
"""
import re
import shutil
from pathlib import Path

FURNITURE = '''
    AdjTable BathroomSink BedsideTable BigCubicle Bookshelf CGMVanguard
    Chair CoffeeTable Coke ConfTable Desk DeskChair
    DigitalKiosk Drawer ElderLadyPatient ElderMalePatient ElectronicsRecycling FemaleVisitor
    FemaleVisitorSit Fridge IVStand KitchenCountertop KitchenSink LitterBin
    MainTable MaleVisitorOnPhone MaleVisitorPhone MaleVisitorSit MetalCabinet MetalCabinetYellow
    MiR100 MiniSofa MonitorAndKeyboard MopCart2 MopCart3 NormalBed
    Nurse NurseDesk NurseTable OfficeChairBlack OfficeChairBlue OfficeChairGrey
    OpScrubs PatientFSit PatientWheelChair PotatoChipChair RecTable Scrubs
    Shower SmallCubicle Sofa SquareShelf StorageRack SurgicalTrolleyMed
    Table Toilet TrashBin VendingMachine VisitorKidSit WhiteCabinet
    WhiteChipChair WoodenChair
'''.split()


def strip_collisions(sdf):
    return re.sub(r'<collision\b.*?</collision>', '', sdf, flags=re.S)


def main(source=None, overlay=None):
    source = Path(source or Path.home() / '.gazebo' / 'models')
    overlay = Path(overlay or Path.home() / '.auction_house' / 'models')
    done = 0
    for name in FURNITURE:
        if not (source / name).is_dir():
            continue
        shutil.copytree(source / name, overlay / name, dirs_exist_ok=True)
        for sdf in (overlay / name).rglob('*.sdf'):
            sdf.write_text(strip_collisions(sdf.read_text()))
        done += 1
    print(f'{done} furniture models without collisions in {overlay}')
