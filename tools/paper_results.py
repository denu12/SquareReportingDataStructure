#!/usr/bin/env python3
"""Regenerate paper data/figures from archived final records, never run experiments."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics as stats
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from rebuild_run_index import observations, reviewed_final_selections
from measurement_bundles import read_bundle

CONTROLS = {'naive', 'brute_force', 'esa_sprk_RUST_EXACT_NOSIMD', 'scan'}
FAMILY = {
    'Morton': 'Morton', 'Morton3D': 'Morton', 'morton_d_dim': 'Morton',
    'MortonPlusCPP': 'MortonPlus', 'MortonPlus3D': 'MortonPlus', 'MortonPlusDDim': 'MortonPlus',
    'esa_sprk_RUST_EXACT': 'SPRK adapted', 'esa_sprk_RUST_EXACT_3D': 'SPRK adapted',
    'esa_sprk_RUST_EXACT_DDIM': 'SPRK adapted',
    'esa_sprk_CHEATING_IDS_ONLY': 'SPRK original',
    'pgm': 'PGM', 'pgm_multidimensional': 'PGM', 'cgal_kd': 'CGAL k-d',
    'esa_kiddo': 'Kiddo', 'boost_lin': 'Boost linear',
    'indexicon_kdtree_adaptive': 'Adaptive k-d',
    'chan_sss':'Chan', 'chan_sss_ddim_MANUALLY_ADAPTED':'Chan',
    'stann_fr':'STANN', 'stann_fr_ddim_MANUALLY_ADAPTED':'STANN',
}
SELECTED = ['MortonPlus', 'SPRK adapted', 'PGM', 'Morton', 'SPRK original',
            'CGAL k-d', 'Kiddo', 'Boost linear', 'Adaptive k-d']


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gm(values):
    return math.exp(stats.mean(math.log(x) for x in values))


def average_ranks(values):
    """Average ranks, exact numeric ties, no display rounding."""
    result = {}
    ordered = sorted(values.items(), key=lambda item: (item[1], item[0]))
    for score in sorted(set(values.values())):
        tied = [a for a, v in ordered if v == score]
        positions = [j + 1 for j, (a, v) in enumerate(ordered) if v == score]
        for a in tied:
            result[a] = stats.mean(positions)
    return result


def supported_function(root):
    """Use the declared capability function without importing the runtime stack."""
    tree = ast.parse((root / 'tools/esa/run.py').read_text())
    names = {'COMPILED_DIMS', 'SPRK_DIMS', 'DYNAMIC_DIMENSION'}
    nodes = [n for n in tree.body if
             isinstance(n, ast.FunctionDef) and n.name == 'supported' or
             isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets)]
    namespace = {}
    exec(compile(ast.Module(nodes, type_ignores=[]), 'declared-capability-policy', 'exec'), namespace)
    return namespace['supported']


def square_backends(root):
    tree = ast.parse((root / 'run_theater.py').read_text())
    return ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'BACKENDS' for t in n.targets)))


def source_policy(root):
    path = root / 'config/paper-results-policy.json'
    return read(path) if path.exists() else {'manuscript_baselines': [], 'measured_algorithm_aliases': {}}


def archived_queue_plans(root, policy):
    requested={r['path']:r for r in policy.get('replacement_queue_plans',[])}
    found={}
    for index_path in sorted((root/'measurements').glob('20*/index.json')):
        for entry in read(index_path).get('bundles',[]):
            if not entry['path'].endswith('/_metadata.jsonl.gz'):
                continue
            for line in read_bundle(index_path.parent,entry).decode('utf-8').splitlines():
                wrapped=json.loads(line)
                path=wrapped.get('path')
                if path in requested:
                    plan=json.loads(wrapped['content'])
                    found[path]=(plan,dict(bundle=(index_path.parent/entry['path']).relative_to(root).as_posix(),path=path,
                        published_content_sha256=hashlib.sha256(wrapped['content'].encode()).hexdigest()))
    missing=set(requested)-set(found)
    if missing:
        raise ValueError('Declared source-selection plan is missing from indexed archives: '+', '.join(sorted(missing)))
    result={'pairs':{},'groups':{}}
    for order,rule in enumerate(policy.get('replacement_queue_plans',[])):
        plan,reference=found[rule['path']]
        evidence=dict(**reference,explanation=rule['evidence'])
        if rule['matching']=='pairs':
            for pair in plan.get('pairs',[]):
                result['pairs'].setdefault((pair['campaign'],pair['case'],pair['algorithm']),
                    (order,rule['source_run'],evidence,pair.get('sha256')))
        elif rule['matching']=='campaign_algorithm_groups':
            for campaigns,algorithms in [('higher_dim','higher_dim_algorithms'),('disk_campaigns','disk_algorithms')]:
                for campaign in plan.get(campaigns,[]):
                    for algorithm in plan.get(algorithms,[]):
                        result['groups'].setdefault((campaign,algorithm),(order,rule['source_run'],evidence,None))
        else:
            raise ValueError('Unknown plan matching policy: '+rule['matching'])
    return result


def planned_source(plans, instance, algorithm):
    if not plans:return None,None
    key=instance['campaign'],instance['case'],algorithm
    candidates=[v for v in (plans['pairs'].get(key),plans['groups'].get((instance['campaign'],algorithm))) if v]
    if candidates:
        _,source,evidence,expected_sha=min(candidates,key=lambda v:v[0])
        if instance.get('input_sha256') and expected_sha and instance['input_sha256']!=expected_sha:
            raise ValueError('Selection plan input differs from catalog: '+str(key))
        return source,evidence
    return None,None


def current_case_profiles(root, selection_contract):
    path = root / 'config/current-result-profiles.json'
    rows = read(path)['profiles'] if path.exists() else []
    result = {}
    for profile in rows:
        scope = profile.get('selection_contract')
        if scope not in (None, 'both', 'current_native', 'historical'):
            raise ValueError('Unknown profile selection contract: ' + str(scope))
        if scope in (None, 'both', selection_contract):
            result[profile['campaign'], profile['case'], profile['algorithm']] = profile
    return result


def load_selected(root, selection_contract='current_native', *, include_unsupported_records=False, archived_observations=None):
    """Select timing versions; reports may additionally display recorded unsupported outcomes.

    Those optional rows do not change production scheduling or default rankings.
    A supplied observation map is the same verified public-archive read shared by
    current/historical report views, not a source of synthetic measurements.
    """
    geometry = read(root / 'config/benchmark.json')['geometry']
    instances = [i for i in read(root / 'campaigns/instances.json') if not i.get('supplementary')]
    campaigns = {i['campaign'] for i in instances}
    archive = observations(root, campaigns, geometry) if archived_observations is None else archived_observations
    grouped = defaultdict(lambda: defaultdict(list))
    for (c, case, a, source, repetition), value in archive.items():
        grouped[c, case, a][source].append(value)
    current = current_case_profiles(root, selection_contract)
    reviewed = {}
    path = root / 'measurements/selections/2026-11-23/disk-2d.json.gz'
    if path.exists():
        with gzip.open(path, 'rt') as stream:
            reviewed = {(p['campaign'], p['case'], p['algorithm']): p for p in json.load(stream)['pairs']}
    if geometry=='disk':
        for path,label,row in reviewed_final_selections(root):
            reviewed[row['campaign'],row['case'],row['algorithm']]=dict(run=label,selection_artifact=path.relative_to(root).as_posix())
    policy = source_policy(root)
    from native_reporting_contracts import NativeContracts
    contracts=NativeContracts(root,policy) if geometry=='disk' and selection_contract=='current_native' else None
    contract_counts=Counter();native_gaps=[]
    plans=archived_queue_plans(root,policy) if geometry=='disk' else []
    support = supported_function(root) if geometry == 'disk' else None
    square = square_backends(root) if geometry == 'square' else None
    rosters = {}
    for c in campaigns:
        path = root / 'campaigns' / c / 'generation.json'
        if not path.exists():
            path = root / 'campaigns' / c / 'disk-definition.json'
        rosters[c] = [a['name'] if isinstance(a, dict) else a for a in read(path)['algorithms']] if geometry == 'disk' else list(square)
    summaries, selected, unresolved = [], [], []
    for i in instances:
        c, case = i['campaign'], i['case']
        for a in rosters[c]:
            dimension_supported = support(a, i, i['dimension'] == 2) if support else i['dimension'] in square[a][1]
            if not dimension_supported and not include_unsupported_records:
                continue
            key = c, case, a
            measured = a
            alias = policy.get('measured_algorithm_aliases', {}).get(a)
            if alias and grouped[c, case, alias['measured_algorithm']]:
                measured = alias['measured_algorithm']
            sources = grouped[c, case, measured]
            source, why, evidence = None, None, None
            profile = current.get(key)
            if profile:
                source, why = profile['source_run'], 'explicit current-result-profiles.json case'
                evidence = profile.get('evidence')
            elif key in reviewed:
                source, why = reviewed[key]['run'], 'reviewed published higher-dimensional case' if 'selection_artifact' in reviewed[key] else 'reviewed disk-2d.json.gz case'
                evidence=reviewed[key].get('selection_artifact')
            else:
                source,evidence=planned_source(plans,i,a)
                if source is not None:why='exact archived replacement-queue plan scope'
                if source is None:
                    for baseline in policy.get('archived_baselines',policy.get('manuscript_baselines', [])):
                        if c in baseline['campaigns'] and a in baseline['algorithms']:
                            source, why = baseline['source_run'], 'declared archived baseline (policy2026-12-03)'
                            evidence=baseline['evidence']
                            break
                if source is None and len(sources) == 1:
                    source, why = next(iter(sources)), 'only retained source'
            historical_source=source
            contract_status,contract_evidence=None,None
            if contracts:
                source,contract_status,contract_evidence=contracts.select(i,a,source,sources)
                if contract_status:
                    contract_counts[contract_status]+=1
                    if source is not None:why=contract_status;evidence=contract_evidence
            base = {k: i[k] for k in ('campaign', 'case', 'dimension', 'n', 'suite', 'parameter_configuration', 'input_instance')}
            base.update(geometry=geometry, algorithm=a, measured_algorithm=measured,
                        family=FAMILY.get(a, a), source_run=source, source_selection=why,
                        selection_evidence=evidence,
                        parameters=i.get('parameters', {}), queries=i.get('queries'),
                        input_sha256=i.get('input_sha256'), alias_evidence=alias.get('evidence') if alias else None,
                        selection_contract=selection_contract,reporting_contract_status=contract_status,reporting_contract_evidence=contract_evidence)
            if include_unsupported_records:
                base['native_dimension_supported'] = dimension_supported
            if contract_status=='current_native_contract_gap':
                base.update(status='current_native_contract_gap',historical_source_run=historical_source,
                            repetitions=0,available_sources=sorted(sources),native_contract_eligible=False)
                native_gaps.append({k:base.get(k) for k in ('campaign','case','dimension','algorithm','input_sha256','historical_source_run','reporting_contract_evidence')})
                summaries.append(base)
                continue
            if source is None:
                base.update(status='unresolved_source' if sources else 'missing_records',
                            available_sources=sorted(sources), repetitions=0)
                unresolved.append({k: base[k] for k in ('campaign', 'case', 'algorithm', 'status', 'available_sources')})
                summaries.append(base)
                continue
            wrappers = sorted(sources.get(source, []), key=lambda r: r['record'].get('repetition', -1))
            repetitions = [r['record'].get('repetition') for r in wrappers]
            assert len(repetitions) == len(set(repetitions)), (key, source, repetitions)
            numeric = []
            for wrapper in wrappers:
                r = wrapper['record']
                native = r.get('result') or r
                selected.append(dict(geometry=geometry, campaign=c, case=case, algorithm=a,
                    measured_algorithm=measured, source_run=source, source_selection=why,
                    repetition=r.get('repetition'), status=r.get('status'),
                    record_sha256=hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest(),
                    source=wrapper.get('source'), record=r))
                t = native.get('query_seconds')
                if r.get('status') in policy.get('timed_statuses', ['success', 'incorrect', 'answer_count_mismatch']) and isinstance(t, (int, float)) and math.isfinite(t) and t > 0:
                    numeric.append(native)
            base.update(repetitions=len(repetitions), statuses=dict(Counter(r['record'].get('status') for r in wrappers)),
                        correctness_admissions=sorted({str(r['record'].get('correctness_admission')) for r in wrappers}),
                        sources=[r.get('source') for r in wrappers])
            if len(numeric) == 3 and len(repetitions) == 3 and not (profile or {}).get('unsupported_dimension'):
                base.update(status='complete', query_seconds=stats.median(r['query_seconds'] for r in numeric),
                            build_seconds=stats.median(r['build_seconds'] for r in numeric) if all(isinstance(r.get('build_seconds'), (int, float)) and math.isfinite(r['build_seconds']) and r['build_seconds'] >= 0 for r in numeric) else None,
                            mean_output_size=stats.median(r.get('answers', r.get('m')) / r['queries'] for r in numeric) if all(isinstance(r.get('answers', r.get('m')), (int, float)) and r.get('queries', 0) > 0 for r in numeric) else None)
            else:
                base['status'] = 'unsupported_dimension' if (profile or {}).get('unsupported_dimension') or all('unsupported' in str(r['record'].get('status')) for r in wrappers) and wrappers else 'missing_selected_records' if not wrappers else 'timeout' if any('timeout' in str(r['record'].get('status')) for r in wrappers) else 'incomplete_or_error'
            summaries.append(base)
    return dict(geometry=geometry, root=root, instances=instances, summaries=summaries,
                selected=selected, unresolved=unresolved, policy=policy,selection_contract=selection_contract,
                native_contract_gaps=native_gaps,native_contract_counts=dict(contract_counts))


def configuration_rows(dataset):
    groups = defaultdict(list)
    for r in dataset['summaries']:
        groups[r['campaign'], r['suite'], r['parameter_configuration'], r['algorithm']].append(r)
    missing_contracts=defaultdict(set)
    for r in dataset['summaries']:
        if r['status']=='current_native_contract_gap' and r['algorithm'] not in CONTROLS:missing_contracts[r['campaign'],r['suite'],r['parameter_configuration']].add(r['algorithm'])
    result = []
    for (c, suite, conf, a), rows in sorted(groups.items()):
        base = dict(campaign=c, suite=suite, configuration=conf, algorithm=a,
                    family=rows[0]['family'], dimension=rows[0]['dimension'],
                    parameters=rows[0]['parameters'], expected_instances=len(rows),
                    complete_instances=sum(r['status'] == 'complete' for r in rows))
        if all(r['status'] == 'complete' for r in rows):
            base.update(query_seconds=stats.median(r['query_seconds'] for r in rows),
                        build_seconds=stats.mean(r['build_seconds'] for r in rows) if all(r.get('build_seconds') is not None for r in rows) else None,
                        mean_output_size=stats.mean(r['mean_output_size'] for r in rows) if all(r.get('mean_output_size') is not None for r in rows) else None,
                        instance_sources=[dict(case=r['case'], source_run=r['source_run'], measured_algorithm=r['measured_algorithm']) for r in rows])
        base['missing_native_contract_algorithms']=sorted(missing_contracts[c,suite,conf])
        base['rank_is_full_field']=not bool(missing_contracts[c,suite,conf])
        base['ranking_scope']='historical_as_written' if dataset.get('selection_contract')=='historical' else 'partial_current_native_population' if missing_contracts[c,suite,conf] else 'complete_timed_selected_population'
        result.append(base)
    grouped = defaultdict(list)
    for r in result:
        if 'query_seconds' in r and r['algorithm'] not in CONTROLS:
            grouped[r['campaign'], r['suite'], r['configuration']].append(r)
    for rows in grouped.values():
        ranks = average_ranks({r['algorithm']: r['query_seconds'] for r in rows})
        for r in rows:
            r['query_rank'] = ranks[r['algorithm']]
            r['rank_population'] = len(rows)
    return result


def headline_results(dataset):
    summaries = dataset['summaries']
    by_case = defaultdict(dict)
    for r in summaries:
        if r['status'] == 'complete' and r['algorithm'] not in CONTROLS:
            by_case[r['campaign'], r['case']][r['algorithm']] = r
    result = {}
    for d in (2, 3):
        instances = [i for i in dataset['instances'] if i['dimension'] == d]
        blocked={(r['campaign'],r['case']) for r in summaries if r['status']=='current_native_contract_gap' and r['algorithm'] not in CONTROLS}
        wins, top2, denominator = 0, 0, len(instances)
        cohort_stats=defaultdict(lambda:dict(instances=0,native_contract_complete_instances=0,available_subset_top_two=0,supported_top_two=0))
        for i in instances:
            rows = by_case[i['campaign'], i['case']]
            cohort='imported' if i['campaign'].startswith(('ESA_','2D_ESA_')) else 'added'
            counter=cohort_stats[cohort];counter['instances']+=1
            complete_contract=(i['campaign'],i['case']) not in blocked
            counter['native_contract_complete_instances']+=complete_contract
            plus = next((r for r in rows.values() if r['family'] == 'MortonPlus'), None)
            if plus:
                faster = sum(r['query_seconds'] < plus['query_seconds'] for r in rows.values())
                counter['available_subset_top_two']+=faster<=1
                if complete_contract:
                    wins += faster == 0
                    top2 += faster <= 1
                    counter['supported_top_two']+=faster<=1
        incomplete=sum((i['campaign'],i['case']) in blocked for i in instances)
        result[f'plus_{d}d'] = dict(instances=denominator, wins=wins if not incomplete else None, top_two=top2 if not incomplete else None,
            wins_lower_bound=wins,top_two_lower_bound=top2,blocked_current_native_instances=incomplete,cohorts=dict(cohort_stats),
            win_percent=100*wins/denominator if denominator and not incomplete else None,
            top_two_percent=100*top2/denominator if denominator and not incomplete else None,
            top_two_lower_bound_percent=100*top2/denominator if denominator else None,
            missing_or_ambiguous_pairs=sum(r['status'] in {'unresolved_source', 'missing_records'} for r in summaries if r['dimension'] == d),
            policy='Count strict faster implementations on each instance; ties share win/top-two eligibility; incomplete competitors have no numeric score and remain in coverage counts.')
        algorithms = {r['algorithm'] for r in summaries if r['dimension'] == d}
        complete = [a for a in algorithms if all(a in by_case[i['campaign'], i['case']] for i in instances)]
        # A family changes machine IDs on imported3D inputs; compare by family for this global population.
        family_cases = defaultdict(dict)
        for i in instances:
            for r in by_case[i['campaign'], i['case']].values():
                family_cases[r['family']][i['campaign'], i['case']] = r
        common = {f: rows for f, rows in family_cases.items() if len(rows) == denominator}
        scores = {f: gm(r['query_seconds'] for r in rows.values()) for f, rows in common.items()}
        result[f'complete_common_{d}d_ranking_status']='blocked_current_native_population' if incomplete else 'historical_as_written' if dataset.get('selection_contract')=='historical' else 'complete_timed_selected_population'
        result[f'complete_common_{d}d_ranking'] = [] if incomplete else [dict(family=f, rank=n+1,
            query_geomean_seconds=s, relative_to_fastest=s/min(scores.values()), instances=denominator)
            for n, (f, s) in enumerate(sorted(scores.items(), key=lambda x:(x[1],x[0])))]
    return result


def library_name(algorithm):
    if algorithm in {'Morton','Morton3D','morton_d_dim','MortonPlusCPP','MortonPlus3D','MortonPlusDDim'}:return 'Morton'
    for prefix,name in [('esa_sprk','SPRK'),('boost_','Boost'),('indexicon_','Indexicon'),('cgal_','CGAL'),('pgm','PGM'),('psi_','SpaceTreeLib'),('lsi_','libspatialindex'),('thst_','THST'),('esa_snn','SNN'),('esa_sklearn','scikit-learn'),('chan_','Chan'),('stann_','STANN')]:
        if algorithm.startswith(prefix):return name
    return {'esa_grid':'ESA benchmark code','esa_orthtree':'ESA benchmark code','esa_kiddo':'Kiddo'}.get(algorithm,algorithm)


def library_top_five(dataset):
    selected={'Morton','SPRK','PGM','CGAL','Boost','Indexicon','Kiddo'}
    values=defaultdict(dict)
    for r in dataset['summaries']:
        if r['status']!='complete' or r['algorithm'] in CONTROLS:continue
        key=r['campaign'],r['case'];library=library_name(r['algorithm'])
        values[key][library]=min(values[key].get(library,math.inf),r['query_seconds'])
    result=[]
    for name,predicate in [('all_planar',lambda i:i['dimension']==2),('added_planar',lambda i:i['dimension']==2 and not i['campaign'].startswith('2D_ESA_')),('added_3d',lambda i:i['dimension']==3 and not i['campaign'].startswith('ESA_'))]:
        instances=[i for i in dataset['instances'] if predicate(i)]
        selected_places=0;available_places=0
        for i in instances:
            scores=values[i['campaign'],i['case']];position=0
            for value in sorted(set(scores.values())):
                tied=[lib for lib,v in scores.items() if v==value]
                slots=min(len(tied),max(0,5-position));position+=len(tied)
                if slots:
                    available_places+=slots
                    selected_places+=slots*sum(lib in selected for lib in tied)/len(tied)
        expected_places=5*len(instances)
        result.append(dict(cohort=name,instances=len(instances),expected_places=expected_places,available_places=available_places,selected_library_places=selected_places,percent=100*selected_places/expected_places if expected_places else None,
            method='fastest complete implementation per library per instance; top-five library slots, fractional allocation for exact ties at cutoff',selected_libraries=sorted(selected)))
    return result


def claim_checks(dataset, configurations):
    """Keep archived values separate from the manuscript claims being checked."""
    result=[]
    def claim(name,manuscript,archived,method,status=None):
        if status is None:
            status='matches' if isinstance(archived,(int,float)) and isinstance(manuscript,(int,float)) and math.isclose(archived,manuscript,rel_tol=0,abs_tol=1e-9) else 'different'
        result.append(dict(claim=name,manuscript_value=manuscript,archived_value=archived,status=status,method=method))
    instances=dataset['instances']
    claim('primary input instances',819 if dataset['geometry']=='disk' else 540,len(instances),'campaign catalog, supplementary instances excluded')
    pairs=[r for r in dataset['summaries'] if r['algorithm'] not in CONTROLS]
    if dataset['geometry']=='disk':
        claim('supported implementation-instance pairs',34002,len(pairs),'declared campaign roster and capability policy; controls/compiler auxiliary excluded')
        claim('scheduled final repetitions',102006,len(pairs)*3,'three configured repetitions per supported paper pair; not successful numeric timings')
        configs={(i['campaign'],i['suite'],i['parameter_configuration']) for i in instances}
        claim('parameter configurations',427,len(configs),'unique campaign/suite/configuration in primary instance catalog')
        added=[i for i in instances if not (i['campaign'].startswith('2D_ESA_') or i['campaign'].startswith('ESA_'))]
        claim('added input instances',490,len(added),'seven non-ESA primary campaigns')
        claim('added median n',4000000,stats.median(i['n'] for i in added),'one weight per input instance, independent of algorithms/repetitions')
        claim('output-size terminology','median output size per query per input instance','mean output size per query, followed by a median across instances','Native batches retain total answers/queries, not individual-query counts. A within-instance count median cannot equal fractional values such as0.216.','wording_discrepancy')
        canonical={(r['campaign'],r['case']):r for r in dataset['summaries'] if r['family']=='Morton' and r['status']=='complete'}
        means=[canonical[i['campaign'],i['case']]['mean_output_size'] for i in added if (i['campaign'],i['case']) in canonical and canonical[i['campaign'],i['case']].get('mean_output_size') is not None]
        if len(means)==len(added):
            claim('added per-instance mean output size range',[.216,788004],[min(means),max(means)],'answers/queries from the canonical Morton batch; this is a MEAN, not the median queried output size','matches_rounded' if round(min(means),3)==.216 and round(max(means))==788004 else 'different')
            claim('added median of instance mean output sizes',923,stats.median(means),'median across input-instance means; no individual-query medians retained','matches_rounded' if round(stats.median(means))==923 else 'different')
        h=headline_results(dataset)
        for key,numerator in [('plus_2d',289),('plus_3d',109)]:
            v=h[key];observed=v['wins'] if key.endswith('2d') else v['top_two']
            if v.get('blocked_current_native_instances'):
                observed=dict(supported_lower_bound=v['top_two_lower_bound'],denominator=v['instances'],cohorts=v['cohorts'],full_current_native_count=None)
                claim('MortonPlus 3D top-two instances',numerator,observed,'At least109 supported by unaffected195 added3D; imported15 full-field native ranks blocked; subset ranks are not a full-field claim','supported_lower_bound_incomplete_current_native_population')
                continue
            claim('MortonPlus planar wins' if key.endswith('2d') else 'MortonPlus 3D top-two instances',numerator,observed,'per-instance medians; all complete selected implementations on that instance; strict faster comparison', 'unresolved_selection' if v['missing_or_ambiguous_pairs'] else None)
        for campaign,dimension in [('static',2),('Static3D',3)]:
            rows=[r for r in configurations if r['campaign']==campaign and r['suite']=='uniform-uniform' and r['parameters'].get('target_answers')==1000 and r['family']=='Morton']
            value=rows[0].get('mean_output_size') if rows else None
            claim(f'uniform k1000 mean reported points {dimension}D',993.2 if dimension==2 else 959.9,value,'arithmetic mean across five per-instance means; native integer batch output','matches_rounded' if value is not None and round(value,1)==(993.2 if dimension==2 else 959.9) else 'different')
        for campaign,dimension,manuscript in [('static',2,5.80),('GeographyLarge',2,2.85)]:
            rows=[r for r in configurations if r['campaign']==campaign and r['family']=='PGM' and 'query_rank' in r]
            value=stats.mean(r['query_rank'] for r in rows) if rows else None
            claim(f'PGM average configuration rank {campaign}',manuscript,value,'complete five-seed configuration query medians, average exact-tie ranks against full timed field','matches_rounded' if value is not None and round(value,2)==manuscript else 'different')
        for campaign,manuscript in [('static',6.60),('GeographyLarge',15.55)]:
            rows=[r for r in configurations if r['campaign']==campaign and r['family']=='SPRK original' and 'query_rank' in r]
            value=stats.mean(r['query_rank'] for r in rows) if rows else None
            claim(f'SPRK original average configuration rank {campaign}',manuscript,value,'same complete five-seed ranking population','matches_rounded' if value is not None and round(value,2)==manuscript else 'different')
        for campaign,dimension,manuscript in [('static',2,.23),('Static3D',3,.44)]:
            rows=[r for r in configurations if r['campaign']==campaign and r['suite']=='uniform-uniform' and r['parameters'].get('target_answers')==1 and r['family']=='PGM' and 'query_seconds' in r]
            value=rows[0]['query_seconds']*1000 if rows else None
            claim(f'PGM uniform rare-output batch milliseconds {dimension}D',manuscript,value,'median of five instance query medians, seconds times1000','matches_rounded' if value is not None and round(value,2)==manuscript else 'different')
        for radius,n,manuscript in [(500,1000000,5.7),(500,5000000,28.5),(5000,1000000,177.6),(5000,5000000,887.6)]:
            rows=[r for r in configurations if r['campaign']=='GeographyLarge' and r['family']=='Morton' and r['parameters'].get('n')==n and r['parameters'].get('radius_projected_metres')==radius]
            value=rows[0].get('mean_output_size') if rows else None
            claim(f'Geographic mean output n{n} r{radius}',manuscript,value,'arithmetic mean of the five exact Morton batch output means','matches_rounded' if value is not None and round(value,1)==manuscript else 'different')
        high=[i for i in instances if i['dimension']>=96]
        claim('96--960D input instances',30,len(high),'primary campaign catalog dimensional cohort')
        lookup={(r['campaign'],r['case'],r['algorithm']):r for r in dataset['summaries']}
        for a in ('esa_sprk_CHEATING_IDS_ONLY','esa_sprk_RUST_EXACT_DDIM','esa_snn','esa_snn_rust','esa_grid','esa_vptree'):
            rows=[lookup.get((i['campaign'],i['case'],a)) for i in high]
            complete=sum(r is not None and r['status']=='complete' for r in rows)
            unknown=sum(r is None or r['status'] in {'unresolved_source','missing_records','current_native_contract_gap'} for r in rows)
            claim(f'96--960D complete instances {a}',15 if a=='esa_vptree' else 20,complete,'three numeric final repetitions required; no dimension limit classified as algorithm failure','unresolved_selection' if unknown else None)
        for cohort in library_top_five(dataset):
            expected=97.9 if cohort['cohort']=='added_3d' else 92.7
            value=cohort['percent']
            claim('selected-library top-five share '+cohort['cohort'],expected,value,cohort['method']+'; planar manuscript cohort is linguistically ambiguous, so both all345 and added295 are reported','matches_rounded' if value is not None and round(value,1)==expected else 'different')
    else:
        claim('scheduled final repetitions including scan control',48195,len(dataset['summaries'])*3,'all declared square BACKENDS supported per instance, three scheduled repetitions')
    walls=[r['record'].get('wall_seconds') for r in dataset['selected']]
    measured=[v for v in walls if isinstance(v,(int,float)) and math.isfinite(v) and v>=0]
    claim('geometry-specific final-only lower bound versus combined machine-days claim',31,sum(measured)/86400,'Manuscript31days covers both geometries and screening/admission. This lower bound covers only this geometry and selected retained FINAL wall times; other work omitted and missing wall fields counted separately.','lower_bound_only_not_a_verification_of_31_days')
    result.append(dict(claim='selected final records missing wall_seconds',archived_value=len(walls)-len(measured),status='coverage',method='missing is not zero'))
    return result


def competitor_table(dataset):
    """The manuscript appendix defines its IDs on the295 added planar cases."""
    instances=[i for i in dataset['instances'] if i['dimension']==2 and not i['campaign'].startswith('2D_ESA_')]
    keys={(i['campaign'],i['case']) for i in instances}
    matrix=defaultdict(dict);order=[]
    for r in dataset['summaries']:
        if r['dimension']!=2 or r['algorithm'] in CONTROLS:continue
        if r['algorithm'] not in order:order.append(r['algorithm'])
        if (r['campaign'],r['case']) in keys and r['status']=='complete':matrix[r['algorithm']][r['campaign'],r['case']]=r
    reference=matrix.get('Morton',{})
    if set(reference)!=keys:return []
    scores={a:gm(rows[k]['query_seconds']/reference[k]['query_seconds'] for k in keys) for a,rows in matrix.items() if set(rows)==keys}
    complete=sorted(scores,key=lambda a:(scores[a],order.index(a)))
    remainder=sorted((a for a in order if a not in complete),key=lambda a:(-len(matrix[a]),order.index(a)))
    rows=[dict(rank=j+1,algorithm=a,family=FAMILY.get(a,a),complete_instances=len(matrix[a]),configured_instances=len(keys),query_ratio_geomean_relative_to_morton=scores.get(a),ordering='geometric mean on all295 common new planar instances' if a in scores else 'coverage descending; ties in declared roster order') for j,a in enumerate(complete+remainder)]
    main_families={r['family'] for r in rows}
    outside=sorted({r['algorithm'] for r in dataset['summaries'] if r['algorithm'] not in CONTROLS and r['family'] not in main_families},key=lambda a:(0 if a=='indexicon_octree' else 1,a))
    for a in outside:
        rows.append(dict(rank=len(rows)+1,algorithm=a,family=FAMILY.get(a,a),complete_instances=0,configured_instances=0,query_ratio_geomean_relative_to_morton=None,ordering='outside main planar roster; display ID only, not a measured planar rank'))
    return rows


def write_csv(path, rows):
    rows = list(rows)
    fields = sorted(set(k for row in rows for k in row))
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def figures(dataset, configurations, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})
    data_out = out / 'plot-data'
    data_out.mkdir()
    figure_out = out / 'figures'
    figure_out.mkdir()
    manifest = []
    def save(name, rows, plotter, reduction, caption):
        write_csv(data_out / (name + '.csv'), rows)
        fig = plotter(rows)
        historical=dataset.get('selection_contract')=='historical'
        if historical:fig.suptitle('Historical as-written archive selection',fontsize=10)
        fig.tight_layout(rect=getattr(fig,'_paper_layout_rect',(0,0,1,.92 if historical else 1)))
        fig.savefig(figure_out / (name + '.pdf'), metadata={'CreationDate': None, 'ModDate': None})
        fig.savefig(figure_out / (name + '.png'), dpi=150)
        plt.close(fig)
        manifest.append(dict(name=name, figure=f'figures/{name}.pdf', data=f'plot-data/{name}.csv',
                             records=len(rows), reduction=reduction, caption=caption,
                             status='regenerated' if rows else 'blocked_no_selected_data',selection_contract=dataset.get('selection_contract')))
    def bars(rows, ylabel='Total query time (ms)'):
        dimensions=sorted({r['dimension'] for r in rows})
        fig, axes=plt.subplots(1,max(1,len(dimensions)),figsize=(10,3.8),squeeze=False)
        for ax,d in zip(axes[0],dimensions):
            chosen=[r for r in rows if r['dimension']==d]
            chosen.sort(key=lambda r: SELECTED.index(r['family']))
            ax.barh([r['family'] for r in chosen],[r['value'] for r in chosen])
            ax.invert_yaxis();ax.set_xlabel(ylabel);ax.set_title(f'{d}D')
        return fig
    def lines(rows, xname='n', ylabel='Total query time (ms)', logx=False, root_axis=False):
        import numpy as np
        dims=sorted({r['dimension'] for r in rows});fig,axes=plt.subplots(1,max(1,len(dims)),figsize=(10,4),squeeze=False)
        for ax,d in zip(axes[0],dims):
            for family in SELECTED:
                chosen=sorted([r for r in rows if r['dimension']==d and r['family']==family],key=lambda r:r['x'])
                if chosen:ax.plot([r['x'] for r in chosen],[r['value'] for r in chosen],marker='o',label=family)
            if logx:ax.set_xscale('log')
            if root_axis:
                ax.set_yscale('function',functions=(lambda x:np.maximum(x,0)**.25,lambda x:x**4))
                ax.set_ylim(bottom=0)
                maxvalue=max((r['value'] for r in rows if r['dimension']==d),default=1)
                ticks=[float(j**4) for j in range(1,math.ceil(maxvalue**.25)+1)]
                ax.set_yticks(ticks)
                ax.set_ylim(0,maxvalue*1.08)
            ax.set_xlabel(xname);ax.set_ylabel(ylabel + (' (fourth-root scale)' if root_axis else ''));ax.set_title(f'{d}D');ax.grid(alpha=.2)
        axes[0][-1].legend(fontsize=7,bbox_to_anchor=(1,1));return fig
    synthetic=[r for r in configurations if r['campaign'] in ('static','Static3D') and 'query_seconds' in r]
    for name,suite,k in [('synthetic-dimension','uniform-uniform',1000),('synthetic-query-centres','skewed-uniform',1000),('synthetic-uniform-k100','uniform-uniform',100),('synthetic-rare-output','uniform-uniform',1)]:
        rows=[dict(**r,value=r['query_seconds']*1000) for r in synthetic if r['suite']==suite and r['parameters'].get('target_answers')==k and r['family'] in SELECTED]
        save(name,rows,bars,'median of instance medians over all five seeds',f'{suite}; nominal target{k}; native total query batch milliseconds')
    for name,campaigns in [('synthetic-average-query-rank',('static','Static3D')),('geography-average-query-rank',('GeographyLarge',))]:
        groups=defaultdict(list)
        for r in configurations:
            if r['campaign'] in campaigns and r['family'] in SELECTED and 'query_rank' in r:groups[r['dimension'],r['family']].append(r)
        rows=[dict(dimension=d,family=f,value=stats.mean(r['query_rank'] for r in rs),configurations=len(rs),rank_populations=sorted({r['rank_population'] for r in rs})) for (d,f),rs in groups.items()]
        save(name,rows,lambda rows:bars(rows,'Average configuration query rank'),'rank complete five-seed configuration medians against full timed field, then arithmetic mean ranks','Exact ties receive average ranks; missing timings never receive a rank')
    for name,metric in [('synthetic-construction','build_seconds')]:
        groups=defaultdict(list)
        for r in dataset['summaries']:
            if r['campaign'] in ('static','Static3D') and r['family'] in SELECTED and r['status']=='complete' and r.get(metric) is not None:groups[r['dimension'],r['family']].append(r)
        rows=[dict(dimension=d,family=f,value=stats.mean(r[metric] for r in rs)*1000,instances=len(rs)) for (d,f),rs in groups.items()]
        save(name,rows,lambda rows:bars(rows,'Construction time (ms)'),'arithmetic mean of per-instance three-repeat medians','All100 static instances in each dimension; actual contributing count retained')
    for name,radius in [('geography-query-r500',500),('geography-query-r5000',5000)]:
        rows=[]
        for r in configurations:
            p=r['parameters']
            if r['campaign']=='GeographyLarge' and p.get('radius_projected_metres',p.get('radius'))==radius and p.get('n') in (1000000,5000000) and r['family'] in SELECTED and 'query_seconds' in r:
                rows.append(dict(**r,x=p['n'],value=r['query_seconds']*1000))
        save(name,rows,lambda rows:lines(rows),'median of five seed-instance query medians',f'GeographyLarge radius{radius}; n=1million and5million')
    for name,metric in [('input-scaling','query_seconds'),('input-scaling-construction','build_seconds')]:
        rows=[dict(**r,x=r['parameters']['n'],value=r[metric]*1000) for r in configurations if r['campaign'] in ('input_scaling','input_scaling_3d') and r['family'] in SELECTED and r.get(metric) is not None]
        save(name,rows,lambda rows:lines(rows,ylabel='Construction time (ms)' if metric=='build_seconds' else 'Total query time (ms)'),'median query / mean construction of five instance medians','All input-scaling configurations, native seconds converted to milliseconds')
    rows=[dict(**r,x=r['mean_output_size'],value=r['query_seconds']*1000) for r in configurations if r['campaign'] in ('radius_scaling','radius_scaling_3d') and r['family'] in SELECTED and r.get('mean_output_size') is not None and r.get('query_seconds') is not None]
    save('radius-scaling',rows,lambda rows:lines(rows,'Mean reported points per query',logx=True,root_axis=True),'median of five query medians; x is arithmetic mean of instance mean output sizes','Logarithmic x, fourth-root y; measured output sizes, not nominal targets')
    blocked_cases={(r['campaign'],r['case']) for r in dataset['summaries'] if r['status']=='current_native_contract_gap' and r['algorithm'] not in CONTROLS}
    groups=defaultdict(list)
    per_case=defaultdict(list)
    for r in dataset['summaries']:
        if r['campaign'].startswith('2D_ESA_') or r['campaign']=='ESA_graph_embeddings' and r['dimension']==3:
            if r['status']=='complete' and (r['campaign'],r['case']) not in blocked_cases:per_case[r['campaign'],r['case']].append(r)
    for rs in per_case.values():
        ranks=average_ranks({r['algorithm']:r['query_seconds'] for r in rs})
        for r in rs:
            if r['family'] in SELECTED:groups[r['dimension'],r['family']].append((r,ranks[r['algorithm']],len(rs)))
    rows=[dict(dimension=d,family=f,value=stats.mean(x[1] for x in rs),instances=len(rs),rank_populations=sorted({x[2] for x in rs})) for (d,f),rs in groups.items()]
    def esa_rank_plot(rows):
        fig=bars(rows,'Average per-instance query rank')
        if blocked_cases:
            fig.text(.5,.015,'Imported 3D full-field ranks blocked: current-native reporting coverage is incomplete.',ha='center',fontsize=8)
            fig._paper_layout_rect=(0,.10,1,.92 if dataset.get('selection_contract')=='historical' else 1)
        return fig
    save('esa-planar-average-query-rank',rows,esa_rank_plot,'per-instance ranks against all complete timed implementations, then arithmetic mean','50 planar ESA instances; imported3D full-field ranks blocked by current-native gaps' if blocked_cases else '50 planar ESA instances and15 graph3D instances; coverage is explicit')
    manifest[-1]['blocked_current_native_cases']=[dict(campaign=c,case=k) for c,k in sorted(blocked_cases) if any(i['campaign']==c and i['case']==k and i['dimension']==3 for i in dataset['instances'])]
    # This figure illustrates generation distributions, not experimental timings.
    import random
    rng=random.Random(1); samples=[]
    for distribution in ('uniform','normal','skew'):
        for j in range(200):
            x=rng.random() if distribution!='normal' else min(1,max(0,rng.gauss(.5,.125)))
            y=rng.random() if distribution=='uniform' else min(1,max(0,rng.gauss(.5,.125))) if distribution=='normal' else min(1,-.1*math.log(max(rng.random(),1e-300)))
            samples.append(dict(distribution=distribution,x=x,y=y))
    def scatter(rows):
        fig,axes=plt.subplots(1,3,figsize=(10,3))
        for ax,d in zip(axes,('uniform','normal','skew')):
            rs=[r for r in rows if r['distribution']==d];ax.scatter([r['x'] for r in rs],[r['y'] for r in rs],s=5);ax.set_title(d);ax.set_xlim(0,1);ax.set_ylim(0,1);ax.set_aspect('equal')
        return fig
    save('synthetic-distributions-200',samples,scatter,'200 deterministic illustrative draws per distribution, seed1; not benchmark input','Distribution schematic regenerated from published definitions; exact historical random layout is not claimed')
    manifest.extend([dict(name='benchmark-flowchart',status='explanatory_vector_not_measurement',source='campaigns/README.md',reason='Editable explanatory vector asset; no archived timing data'),dict(name='contiguous',status='explanatory_vector_not_measurement',reason='Morton interval schematic, not an experimental result')])
    write(out/'figure-manifest.json',manifest)
    return manifest


def export_dataset(dataset, out, plots=True):
    out.mkdir(parents=True)
    for name,key in [('selected-runs','selected'),('instance-summary','summaries')]:
        with (out/(name+'.jsonl')).open('w') as stream:
            for row in dataset[key]:stream.write(json.dumps(row,sort_keys=True,allow_nan=False)+'\n')
    configs=configuration_rows(dataset)
    write_csv(out/'configuration-summary.csv',configs)
    write(out/'unresolved-selection.json',dataset['unresolved'])
    write(out/'native-contract-gaps.json',dataset.get('native_contract_gaps',[]))
    write(out/'native-contract-summary.json',dict(selection_contract=dataset.get('selection_contract'),counts=dataset.get('native_contract_counts',{}),gap_pairs=len(dataset.get('native_contract_gaps',[])),controls=sum(r['algorithm'] in CONTROLS for r in dataset.get('native_contract_gaps',[]))))
    write(out/'coverage-gaps.json',[{k:r.get(k) for k in ('campaign','case','dimension','algorithm','measured_algorithm','source_run','status','repetitions','statuses','source_selection')} for r in dataset['summaries'] if r['status']!='complete'])
    write(out/'headline-results.json',headline_results(dataset))
    if dataset['geometry']=='disk':write(out/'library-top-five.json',library_top_five(dataset))
    write(out/'claim-checks.json',claim_checks(dataset,configs))
    if dataset['geometry']=='disk':
        table=competitor_table(dataset)
        write_csv(out/'competitor-table-order.csv',table)
        tex=['% Regenerated from explicitly labelled archive selections; see reproduction-report.json and CSV for contract/provenance.','\\begin{tabular}{r l r r}','\\toprule','ID & Implementation & Complete / configured & Query ratio to Morton \\\\','\\midrule']
        for row in table:
            ratio='---' if row['query_ratio_geomean_relative_to_morton'] is None else format(row['query_ratio_geomean_relative_to_morton'],'.3f')
            name=row['algorithm'].replace('_','\\_')
            tex.append(f"{row['rank']} & \\texttt{{{name}}} & {row['complete_instances']} / {row['configured_instances']} & {ratio} \\\\")
        tex.extend(['\\bottomrule','\\end{tabular}'])
        (out/'competitor-table-order.tex').write_text('\n'.join(tex)+'\n')
    manifest=figures(dataset,configs,out) if plots and dataset['geometry']=='disk' else []
    write(out/'reproduction-report.json',dict(geometry=dataset['geometry'],input_instances=len(dataset['instances']),
        selected_pairs=len(dataset['summaries']),selected_final_records=len(dataset['selected']),
        status_counts=dict(Counter(r['status'] for r in dataset['summaries'])),
        unresolved_pairs=len(dataset['unresolved']),native_contract_gap_pairs=len(dataset.get('native_contract_gaps',[])),selection_contract=dataset.get('selection_contract'),figures=len(manifest),
        policy=dataset['policy'],raw_measurements_modified=False,
        tables={'competitors':'competitor-table-order.csv uses295 added planar instances, as stated in appendix; taxonomy remains in manuscript','good_competitors':'selected_figure_families in policy; IDs from competitor-table-order.csv'},
        current_native_contract_complete=dataset.get('selection_contract')=='current_native' and not dataset.get('native_contract_gaps') and not dataset['unresolved'],
        limitation='Unresolved sources and missing timings are explicit; partial ranking populations are disclosed and are not certified complete manuscript reproductions.',
        source_identity=dict(generator_sha256=digest(Path(__file__)),reporting_contract_reader_sha256=digest(dataset['root']/'tools/native_reporting_contracts.py'),policy_sha256=digest(dataset['root']/'config/paper-results-policy.json'),catalog_sha256=digest(dataset['root']/'campaigns/instances.json'),
            snapshot_index_sha256={p.parent.name:digest(p) for p in sorted((dataset['root']/'measurements').glob('20*/index.json'))})))
    return configs


def companion_comparison(disk,square,out):
    aliases={'Morton':'morton','Morton3D':'morton_3d','MortonPlusCPP':'morton_plus','MortonPlus3D':'morton_plus_3d',
        'boost_lin':'boost_linear','boost_quad':'boost_quadratic','boost_star':'boost_rstar','cgal_rt':'cgal_range','pgm_multidimensional':'pgm','thst_quad':'thst_quadtree', 'thst_rtree':'thst_rtree'}
    sq={(r['campaign'],r['case'],r['algorithm']):r for r in square['summaries'] if r['status']=='complete'}
    rows=[]
    for r in disk['summaries']:
        s=sq.get((r['campaign'],r['case'],aliases.get(r['algorithm'],r['algorithm'])))
        if r['status']=='complete' and s:
            rows.append(dict(campaign=r['campaign'],case=r['case'],dimension=r['dimension'],disk_algorithm=r['algorithm'],square_algorithm=s['algorithm'],disk_source=r['source_run'],square_source=s['source_run'],disk_query_seconds=r['query_seconds'],square_query_seconds=s['query_seconds'],query_ratio=r['query_seconds']/s['query_seconds'],note='Different query geometry/output count: this is observed disk/box workload ratio, not pure adapter overhead'))
    write_csv(out/'disk-square-comparison.csv',rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True,help='New or empty output directory; never a measurement directory')
    parser.add_argument('--companion',type=Path,help='Companion square repository for paired archived-result export')
    parser.add_argument('--selection-contract',choices=['current_native','historical'],default='current_native',help='Current native eligibility is default; historical explicitly reproduces prior as-written source choices')
    parser.add_argument('--no-plots',action='store_true',help='Stdlib data/provenance export only')
    parser.add_argument('--allow-unresolved',action='store_true',help='Return success for a partial diagnostic export with source/native-contract gaps; blocked keys remain listed')
    args=parser.parse_args()
    output=args.output.resolve()
    if output.exists() and any(output.iterdir()):parser.error('Output must be absent or empty; old figures may not be reused')
    if output.is_relative_to(ROOT/'measurements') or output.is_relative_to(ROOT/'campaigns'):parser.error('Output cannot overwrite source/measurement directories')
    output.mkdir(parents=True,exist_ok=True)
    dataset=load_selected(ROOT,args.selection_contract)
    export_dataset(dataset,output/dataset['geometry'],not args.no_plots)
    unresolved=len(dataset['unresolved'])+len(dataset.get('native_contract_gaps',[]))
    if args.companion:
        other=load_selected(args.companion.resolve(),args.selection_contract)
        export_dataset(other,output/other['geometry'],False)
        unresolved+=len(other['unresolved'])+len(other.get('native_contract_gaps',[]))
        if dataset['geometry']=='disk' and other['geometry']=='square':companion_comparison(dataset,other,output)
    products={p.relative_to(output).as_posix():digest(p) for p in sorted(output.rglob('*')) if p.is_file()}
    write(output/'products.json',products)
    print(json.dumps(dict(output=str(output),geometry=dataset['geometry'],unresolved_pairs=len(dataset['unresolved']),native_contract_gap_pairs=len(dataset.get('native_contract_gaps',[])),selection_contract=args.selection_contract,products=len(products))))
    if unresolved and not args.allow_unresolved:
        raise SystemExit(2)


if __name__=='__main__':
    main()
