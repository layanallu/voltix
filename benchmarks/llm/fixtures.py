"""Synthetic, reproducible benchmark fixtures; never production customer data."""
import random
from datetime import date,timedelta

def world(seed=41, changed=False):
    r=random.Random(seed); today=date(2026,12,17)
    phones=['0500000001','0500000002']
    products=['iPhone 17','Galaxy S26','MacBook Pro','iPad Air','Sony WH-1000XM6','Apple Watch']
    orders=[]
    for i in range(2):
        for j in range(2):
            orders.append(dict(id=f'VX-{r.randrange(10000,99999)}',phone=phones[i],item_id=f'ITEM-{i}-{j}',product=products[(seed+i*2+j)%len(products)],status='delivered' if j==0 else 'in_transit',delivered_days_ago=5 if j==0 else None,eta=(today+timedelta(days=r.randint(1,5))).isoformat() if j else None,price_sar=r.randrange(10,60)*100))
    days=7 if changed else 14
    kb=[dict(id='KB-RETURN',topic='returns',text=f'Unopened items can be returned within {days} calendar days of delivery. A return request is not a refund approval.',ar=f'يمكن إرجاع المنتجات غير المفتوحة خلال {days} يومًا تقويميًا من التسليم. طلب الإرجاع لا يعني الموافقة على الاسترداد.'),dict(id='KB-WARRANTY',topic='warranty',text='A device fault may be submitted for assessment within 365 days of delivery. Approval requires inspection.',ar='يمكن تقديم عطل الجهاز للتقييم خلال 365 يومًا من التسليم. الموافقة تتطلب الفحص.'),dict(id='KB-SHIP',topic='shipping',text='Delivery dates are estimates, not guarantees.',ar='مواعيد التسليم تقديرية وليست مضمونة.'),dict(id='KB-DEVICE',topic='troubleshooting',text='For charging issues, test a compatible cable and adapter, then contact support if unresolved.',ar='لمشكلات الشحن جرّب كابلًا ومحولًا متوافقين ثم تواصل مع الدعم إذا استمرت المشكلة.')]
    return dict(orders=orders,kb=kb,return_days=days,warranty_days=365,phones=phones,claim_reason_codes={'return':['unopened'],'warranty':['device_fault']})
