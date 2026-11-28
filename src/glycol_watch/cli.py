import argparse
import json
from pathlib import Path
from .workflow import Session,deice_DEFAULT_INPUT,deice_DEFAULT_CLOCK
from .profile import deice_BASE_CAPACITY
from .dispatch_receipt.service import deice_export_plan


def deice_main(arguments=None):
    deice_command = argparse.ArgumentParser(description='业务单据复演')
    deice_command.add_argument('--source',type=Path,default=deice_DEFAULT_INPUT)
    deice_command.add_argument('--clock',type=Path,default=deice_DEFAULT_CLOCK)
    deice_actions = deice_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        deice_actions.add_parser(name)
    for name in ('plan','compare','export'):
        deice_task = deice_actions.add_parser(name)
        deice_task.add_argument('--capacity',type=int,default=deice_BASE_CAPACITY)
        deice_task.add_argument('--unavailable',action='append',default=[])
        if name=='export':
            deice_task.add_argument('destination',type=Path)
    deice_retest = deice_actions.add_parser('retest')
    deice_retest.add_argument('--slots',type=int,default=0)
    deice_retest.add_argument('--capacity',type=int,default=deice_BASE_CAPACITY)
    deice_retest.add_argument('--unavailable',action='append',default=[])
    deice_retest.add_argument('--records',type=Path)
    deice_detail = deice_actions.add_parser('record')
    deice_detail.add_argument('reference')
    deice_config = deice_command.parse_args(arguments)
    try:
        session = Session(deice_config.source,deice_config.clock)
        if deice_config.command=='evidence':
            report=session.evidence()
        elif deice_config.command=='rejections':
            report=session.rejection_manifest()
        elif deice_config.command=='record':
            report=session.explain(deice_config.reference)
        elif deice_config.command=='plan':
            report=session.document(deice_config.capacity,deice_config.unavailable)
        elif deice_config.command=='retest':
            deice_records=session.load_retest_records(deice_config.records) if deice_config.records else ()
            report=session.retest(deice_config.slots,deice_config.capacity,deice_config.unavailable,deice_records)
        elif deice_config.command=='compare':
            report=session.difference(deice_config.capacity,deice_config.unavailable)
        else:
            key,plan,_=session.preview(deice_config.capacity,deice_config.unavailable)
            deice_export=deice_export_plan(plan,key)
            deice_config.destination.write_bytes(deice_export.contents)
            report={'sha256':deice_export.sha256,'rows':deice_export.row_count,'file':str(deice_config.destination)}
    except (ValueError,KeyError,OSError) as deice_error:
        deice_command.exit(2,f'{deice_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    deice_main()
