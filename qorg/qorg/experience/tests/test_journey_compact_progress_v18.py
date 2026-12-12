from qorg.qorg.experience.journey_progress import evaluate_progress


def stage(key, doctype, state='available'):
    return {'key':key,'doctype':doctype,'label':key,'state':state,'available':True,'evidence':[],'sequence':10}


def test_open_request_has_no_ready_downstream_stages():
    rows=[stage('request','Material Request','active'),stage('rfq','Request for Quotation'),stage('quote','Supplier Quotation'),stage('order','Purchase Order'),stage('invoice','Purchase Invoice')]
    result=evaluate_progress(rows,'Material Request',[])
    assert [row['state'] for row in result['stages']]==['active','planned','planned','planned','planned']
    assert result['progress_percent']==0
    assert result['blocking'] is False


def test_next_stage_ready_only_after_prior_completion():
    rows=[stage('request','Material Request','completed'),stage('rfq','Request for Quotation'),stage('order','Purchase Order')]
    result=evaluate_progress(rows,'Material Request',[])
    assert [row['state'] for row in result['stages']]==['completed','ready','planned']


def test_disconnected_stage_not_ready_while_earlier_active():
    rows=[stage('request','Material Request','active'),stage('rfq','Request for Quotation'),stage('order','Purchase Order')]
    transitions=[{'from_stage':'request','to_stage':'order','transition_type':'Next'}]
    result=evaluate_progress(rows,'Material Request',transitions)
    assert all(row['state']=='planned' for row in result['stages'][1:])
