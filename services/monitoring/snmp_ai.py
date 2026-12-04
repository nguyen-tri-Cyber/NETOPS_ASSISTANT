"""Read saved SNMP evidence through the existing AI data path."""
import re
from shared.contracts import sse
from services.monitoring.models import Device, AuditLog
from services.monitoring.snmp_service import snmp_evidence


def snmp_data_events(session, data, actor, normalized_question):
    text = normalized_question
    if re.search(r'\b(?:snmp|interface|ifindex|bang thong|cong mang|mac address)\b', text):
        device = session.get(Device,data.device_id) if data.device_id else None
        if not device or not device.enabled or not device.authorized:
            return [sse('delta',{'text':'Chọn một thiết bị đã cấp phép trong ngữ cảnh để đọc bằng chứng SNMP.'}),
                    sse('done',{'status':'ok'})]
        evidence = snmp_evidence(session,device.id,10)
        rows = evidence['snapshots']
        lines = ['SNMP: chỉ dùng snapshot đã lưu; chưa xác định nguyên nhân gốc.']
        if not rows:
            lines.append('Chưa có dữ liệu SNMP đã thu thập cho thiết bị này.')
        elif not rows[0]['ok']:
            lines.append(f"Lần thử mới nhất {rows[0]['measured_at']}: {rows[0]['error_code']}. Không dùng dữ liệu cũ như trạng thái hiện tại.")
        if rows and not rows[0]['current_configuration']:
            lines.append('Chưa có phép đo cho cấu hình/IP hiện tại; các snapshot bên dưới thuộc cấu hình cũ.')
        match = re.search(r'\bifindex\s*[:#]?\s*(\d+)\b',text)
        index = int(match[1]) if match else None
        for snapshot in rows:
            if not snapshot['ok']:
                continue
            ports = snapshot['data'].get('interfaces',[])
            selected = [p for p in ports if index is None or p['if_index']==index]
            scope = 'cấu hình hiện tại' if snapshot['current_configuration'] else 'cấu hình cũ'
            lines.append(f"Đo lúc {snapshot['measured_at']} ({scope}): {len(ports)} interface, {len(snapshot['data'].get('macs',[]))} MAC được cung cấp.")
            for port in selected[:24]:
                def measured(key,unit=''):
                    value=port.get(key)
                    return 'chưa có dữ liệu' if value is None else str(value)+unit
                lines.append(f"ifIndex {port['if_index']}: admin={measured('admin_status')}, oper={measured('oper_status')}; "
                    f"nhận={measured('in_bps',' bps')}, gửi={measured('out_bps',' bps')}; "
                    f"counter lỗi vào/ra={measured('in_errors')}/{measured('out_errors')}.")
            if len(selected)>24:
                lines.append('Đang hiển thị 24 interface đầu; chỉ định ifIndex để đọc cổng cụ thể.')
            if index is None:
                break
        session.add(AuditLog(actor=actor,action='ai.snmp.read',object_type='device',object_id=device.id,detail={'snapshots':len(rows)}))
        session.commit()
        return [sse('tool_result',{'call_id':'snmp','name':'get_snmp','ok':True,'simulated':False,'source':'postgresql','data':evidence}),
                sse('delta',{'text':'\n'.join(lines)}),sse('done',{'status':'ok'})]
    return None
