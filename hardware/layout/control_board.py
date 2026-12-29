"""Build controller review copies from the electrical model and explicit placements."""
from board import *
import regulator
import core_mcu
import contact
import actuator
from route import signals

# C20 (#4): >=1.60mm 4-layer galvanic moat walls + pour-excluded secondary pockets
# for all 6 isolated external actuator channels (2 on B1, 4 on B3).
EXT_MOATS = {
    'B1': [
        ('ISO_MOAT_B1_T',   (0.0, 15.50, 15.00, 17.10)),
        ('ISO_MOAT_B1_MID', (0.0, 21.60, 15.00, 23.20)),
        ('ISO_MOAT_B1_B',   (0.0, 27.40, 15.00, 29.00)),
        ('ISO_MOAT_B1_R',   (13.40, 15.50, 15.00, 29.00)),
    ],
    'B3': [
        ('ISO_MOAT_YAW_T',   (6.60, 4.20, 19.40, 5.80)),
        ('ISO_MOAT_YAW_B',   (6.60, 13.50, 19.40, 15.10)),
        ('ISO_MOAT_YAW_L',   (6.60, 4.20, 8.20, 15.10)),
        ('ISO_MOAT_YAW_R',   (17.80, 4.20, 19.40, 15.10)),
        ('ISO_MOAT_PIT_T',   (50.40, 36.20, 65.60, 37.80)),
        ('ISO_MOAT_PIT_B',   (50.40, 43.40, 65.60, 45.00)),
        ('ISO_MOAT_PIT_L',   (50.40, 36.20, 52.00, 45.00)),
        ('ISO_MOAT_PIT_R',   (64.00, 36.20, 65.60, 45.00)),
        ('ISO_MOAT_ESCL_T',  (15.40, 51.30, 25.40, 52.90)),
        ('ISO_MOAT_ESCL_L',  (15.40, 51.30, 17.20, 60.00)),
        ('ISO_MOAT_ESCL_R',  (23.80, 51.30, 25.40, 60.00)),
        ('ISO_MOAT_ESCR_T',  (29.00, 51.30, 38.60, 52.90)),
        ('ISO_MOAT_ESCR_L',  (29.00, 51.30, 30.80, 60.00)),
        ('ISO_MOAT_ESCR_R',  (37.00, 51.30, 38.60, 60.00)),
    ],
}
EXT_POCKETS = {
    'B1': [
        ('ISO_POCKET_LIFT', (0.0, 17.10, 13.40, 21.60)),
        ('ISO_POCKET_AUX',  (0.0, 23.20, 13.40, 27.40)),
    ],
    'B3': [
        ('ISO_POCKET_YAW',   (8.20, 5.80, 17.80, 13.50)),
        ('ISO_POCKET_PITCH', (52.00, 37.80, 64.00, 43.40)),
        ('ISO_POCKET_ESCL',  (17.20, 52.90, 23.80, 60.00)),
        ('ISO_POCKET_ESCR',  (30.80, 52.90, 37.00, 60.00)),
    ],
}


def place(s):
    for region in (regulator,core_mcu,contact,actuator):
        region.place(s)
        region.power(s)
    with (HW/'layout'/(s.id+'place.csv')).open(encoding='ascii') as f:
        for row in csv.DictReader(f):
            require(row['face'] in ('F','B'),'assembly face')
            s.put(row['reference'],float(row['x_mm']),float(row['y_mm']),int(row['ccw_deg']),row['face']=='B')
    s.barriers = [box for _, box in EXT_MOATS[s.id]]
    for name, box in EXT_MOATS[s.id]:
        s.zone(name, None, rect(*box), None, pour_only=False)
    for name, box in EXT_POCKETS[s.id]:
        s.zone(name, None, rect(*box), None, pour_only=True)
    s.planes_now()


def solve(s,variant=1,rounds=5):
    widths={'V33':.18,'GND':.18,'V5M':.24,'V5L':.40,'VB':.25,'FEED5':.26,'BUS':.21,
            'SW':.46,'COIL_G':.22,'COIL_N':.38,'COIL_P':.30,'SH_LOW':.34}
    order=['V5M','V5L','FEED5','SH_LOW','VB','NRST','SWD_NRST','ARM_STB','ARM_REQ','WDI','WD_OK','CLEAR_N',
           'RUN_LOCAL','COIL_G','SWDIO','SWCLK','IMU_CLK','SCL','SDA','BOOT0','BOOT1']
    return signals(s,widths=widths,priority=order,via_cost=36,variant=variant,rounds=rounds,
                   clear=.165,via=.275,signal=.16)


def run(id):
    require(id in ('B1','B3'),'controller board required')
    s=Board(id)
    place(s)
    if '--placement' not in sys.argv:
        solve(s,int(os.environ.get('ROUTE_ORDER','3')),int(os.environ.get('PASSES','90')))
    for l,tag in [(B,'BACK_RETURN'),(F,'TOP_RETURN')]:
        z=s.zone(tag,'GND',rect(.1,.1,s.w-.1,s.h-.1),l,.22,0)
    from markings import mark_controller
    mark_controller(s)
    s.save()
    check=drc(s.id,s.path,2)
    if any(check[k] for k in ('violations','schematic_parity','unconnected_items')):
        raise SystemExit(1)

if __name__=='__main__':
    run(sys.argv[1])
