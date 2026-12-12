from qorg.qorg.experience.journey_graph import build_graph, prerequisites_satisfied
from qorg.qorg.experience.journey_progress import evaluate_progress


def s(key, sequence, group=None, state="available"):
    return {"key":key,"label":key.title(),"doctype":key.title(),"sequence":sequence,"parallel_group":group,"state":state,"available":True,"evidence":[]}


def edge(a,b,kind="Next",**extra):
    return {"from_stage":a,"to_stage":b,"transition_type":kind,**extra}


def test_parallel_stages_are_grouped_without_duplication():
    stages=[s("request",10),s("technical",20,"evaluation"),s("financial",30,"evaluation"),s("award",40)]
    transitions=[edge("request","technical","Parallel",parallel_group="evaluation"),edge("request","financial","Parallel",parallel_group="evaluation"),edge("technical","award","Join",join_policy="All"),edge("financial","award","Join",join_policy="All")]
    graph=build_graph(stages,transitions)
    assert graph["is_branched"] is True
    flattened=[key for lane in graph["lanes"] for key in lane["stages"]]
    assert sorted(flattened)==sorted(x["key"] for x in stages)
    assert len(flattened)==len(set(flattened))


def test_join_all_waits_for_every_parallel_predecessor():
    stages=[s("technical",10,state="completed"),s("financial",20,state="active"),s("award",30)]
    transitions=[edge("technical","award","Join",join_policy="All"),edge("financial","award","Join",join_policy="All")]
    result=evaluate_progress(stages,transitions=transitions)
    award=next(x for x in result["stages"] if x["key"]=="award")
    assert award["state"]=="planned"


def test_join_any_becomes_ready_after_one_predecessor():
    stages=[s("technical",10,state="completed"),s("financial",20,state="active"),s("award",30)]
    transitions=[edge("technical","award","Join",join_policy="Any"),edge("financial","award","Join",join_policy="Any")]
    result=evaluate_progress(stages,transitions=transitions)
    award=next(x for x in result["stages"] if x["key"]=="award")
    assert award["state"]=="ready"


def test_branch_is_ready_when_its_source_is_complete():
    stages=[s("request",10,state="completed"),s("direct",20),s("competitive",30)]
    transitions=[edge("request","direct","Branch",branch_key="Direct Purchase"),edge("request","competitive","Branch",branch_key="Competitive Purchase")]
    result=evaluate_progress(stages,transitions=transitions)
    assert {x["key"]:x["state"] for x in result["stages"]}["direct"]=="ready"
    assert len(result["graph"]["lanes"])==3


def test_return_and_reopen_are_corrective_not_forward_prerequisites():
    stages=[s("request",10,state="completed"),s("order",20,state="completed")]
    transitions=[edge("request","order"),edge("order","request","Return"),edge("order","request","Reopen")]
    graph=build_graph(stages,transitions)
    assert graph["is_branched"] is True
    assert len([x for x in graph["edges"] if x["transition_type"] in {"Return","Reopen"}])==2
