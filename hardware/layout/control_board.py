"""Build controller review copies from the electrical model and explicit placements."""
from board import *
import regulator
import core_mcu
import contact
import actuator
from route import signals


def place(s):
    for region in (regulator,core_mcu,contact,actuator):
        region.place(s)
        region.power(s)
    with (HW/'layout'/(s.id+'place.csv')).open(encoding='ascii') as f:
        for row in csv.DictReader(f):
            require(row['face'] in ('F','B'),'assembly face')
            s.put(row['reference'],float(row['x_mm']),float(row['y_mm']),int(row['ccw_deg']),row['face']=='B')
    s.planes_now()


def solve(s,variant=1,rounds=5):
    widths={'V33':.18,'GND':.18,'V5M':.24,'V5L':.40,'VB':.25,'FEED5':.26,'BUS':.21,
            'SW':.46,'COIL_G':.22,'COIL_N':.38,'COIL_P':.30,'SH_LOW':.34}
    order=['V5M','V5L','FEED5','SH_LOW','VB','NRST','ARM_STB','ARM_REQ','WDI','WD_OK','CLEAR_N',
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
