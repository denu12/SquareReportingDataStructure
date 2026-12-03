"""Per-case output-contract eligibility from published plans, versions and records.

A run label is not a version. This module never executes or queues experiments.
"""
from collections import defaultdict
import hashlib,json
from pathlib import Path
from measurement_bundles import read_bundle

PRIMARY='ddim-all-three-sprk-20261012-v2'
TARGET={'ann_fr','boost_lin','boost_quad','boost_star','brute_force','cgal_kd','esa_sklearn_kd','esa_sklearn_ball','esa_snn','esa_nanoflann'}
EXPECTED={'ann_fr':'point_ids_only','boost_lin':'integer_points','boost_quad':'integer_points','boost_star':'integer_points','brute_force':'point_ids_only','cgal_kd':'floating_points','esa_sklearn_kd':'point_ids_only','esa_sklearn_ball':'point_ids_only','esa_snn':'point_ids_only','esa_nanoflann':'point_ids_and_distances'}

class NativeContracts:
    def __init__(self,root,policy):
        self.root=Path(root);self.rule=policy.get('native_reporting_contract')
        self.planned={};self.native_programs={};self.references={};self.states={};self.archive_cache={}
        if not self.rule:return
        for evidence in self.rule['source_snapshots']:
            data=(self.root/evidence['path']).read_bytes()
            if hashlib.sha256(data).hexdigest()!=evidence['sha256']:raise ValueError('Reporting-contract source snapshot changed: '+evidence['path'])
        follow=self.rule['followup'];metadata=self.bundle(follow['bundle'])
        def item(name):
            value=metadata[name]
            self.references[name]=dict(bundle=follow['bundle'],path=name,content_sha256=hashlib.sha256(value.encode()).hexdigest())
            return value
        plan=json.loads(item(follow['plan']));hashes=json.loads(item(follow['hashes']));jobs=[json.loads(line) for line in item(follow['jobs']).splitlines() if line.strip()]
        for job in plan['jobs']:
            key=job['campaign'],job['case'],job['algorithm'],job['source_run'],job['repetition']
            if key in self.planned:raise ValueError('Duplicate native-contract plan key: '+str(key))
            self.planned[key]=job
        for row in jobs:
            a=row.get('algorithm')
            if a not in TARGET or not self.native_payload(a,row):continue
            key=row['campaign'],row['case'],a,row['source_run'],row['repetition'];job=self.planned.get(key)
            if not job or row.get('input_sha256')!=job.get('input_sha256'):continue
            program=self.program(job['command'])
            if program not in hashes:continue
            self.native_programs[program]=dict(program_sha256=hashes[program],example_key=list(key),native_payload=dict(output_contract=row.get('output_contract'),output_representation=row.get('output_representation')))
        self.hashes=hashes
        # Source hash plus the exact state binary identity binds the reviewed
        # primary Boost branch; older pair<ID> adapters are not interchangeable.
        primary=self.rule['primary_provenance'];raw=self.bundle(primary['bundle'])
        source_map=json.loads(raw[primary['source_hashes']]);binary_map=json.loads(raw[primary['binary_hashes']])
        if source_map.get('src/runner/dimensional/foreign_check.cpp')!=primary['foreign_sha256']:raise ValueError('Primary Boost source identity mismatch')
        matches=[v for k,v in binary_map.items() if k.endswith('/check_boost')]
        if set(matches)!={primary['boost_binary_sha256']}:raise ValueError('Primary Boost binary identity mismatch')
        self.primary_proof=dict(bundle=primary['bundle'],source_hashes_path=primary['source_hashes'],binary_hashes_path=primary['binary_hashes'],foreign_sha256=primary['foreign_sha256'],boost_binary_sha256=primary['boost_binary_sha256'])

    def bundle(self,relative):
        if relative not in self.archive_cache:
            path=self.root/relative;directory=self.root/'measurements'/Path(relative).parts[1]
            index=json.loads((directory/'index.json').read_text())
            local=path.relative_to(directory).as_posix();entry=next(e for e in index['bundles'] if e['path']==local)
            self.archive_cache[relative]={row['path']:row['content'] for row in map(json.loads,read_bundle(directory,entry).decode().splitlines())}
        return self.archive_cache[relative]

    @staticmethod
    def program(command):return command[1] if len(command)>1 and command[1].endswith('python_check.py') else command[0]

    @staticmethod
    def native_payload(algorithm,row):
        if row.get('status') not in {'success','incorrect','answer_count_mismatch'}:return False
        payload=row.get('result') or row
        if payload.get('output_contract',row.get('output_contract'))!=EXPECTED[algorithm]:return False
        return not algorithm.startswith('boost_') or payload.get('output_representation',row.get('output_representation'))=='native_boost_points'

    def attempts(self,instance,algorithm,source,wrappers):
        if len(wrappers)!=3 or {w['record'].get('repetition') for w in wrappers}!={0,1,2}:return None
        evidence=[]
        for wrapper in wrappers:
            row=wrapper['record'];rep=row['repetition'];key=instance['campaign'],instance['case'],algorithm,source,rep
            if wrapper.get('source',{}).get('path')!=self.rule['followup']['jobs']:return None
            job=self.planned.get(key)
            if not job or not job.get('input_sha256') or row.get('input_sha256')!=job['input_sha256']:return None
            if instance.get('input_sha256') and instance['input_sha256']!=job['input_sha256']:raise ValueError('Native version plan input differs from catalog: '+str(key))
            if job.get('dimension')!=instance['dimension']:return None
            program=self.program(job['command']);proof=self.native_programs.get(program)
            if not proof or proof['program_sha256']!=self.hashes.get(program):return None
            if program.endswith('python_check.py') and proof['program_sha256']!=self.rule['native_python_sha256']:return None
            evidence.append(dict(repetition=rep,command=job['command'],program_sha256=proof['program_sha256'],input_sha256=job['input_sha256'],status=row.get('status'),native_mode_evidence=proof))
        return dict(kind='complete_native_version_followup',repetitions=evidence,references=self.references,scope='Version/outcome provenance; timeout is not numeric timing or startup proof')

    def boost(self,wrappers):
        if not wrappers:return None
        for wrapper in wrappers:
            reference=wrapper.get('source',{});path=reference.get('path','')
            if not path.endswith('/'+PRIMARY+'/final/state.json'):return None
            content=self.bundle(reference['bundle']).get(path)
            if content is None:return None
            if (reference['bundle'],path) not in self.states:self.states[reference['bundle'],path]=json.loads(content)
            binaries=self.states[reference['bundle'],path].get('identity',{}).get('binaries',{})
            actual={v for p,v in binaries.items() if p.endswith('/check_boost')}
            if actual!={self.rule['primary_provenance']['boost_binary_sha256']}:return None
        return dict(kind='reviewed_primary_native_boost_points',**self.primary_proof,states=[w['source'] for w in wrappers])

    def select(self,instance,algorithm,source,sources):
        if not self.rule or source!=PRIMARY or algorithm not in TARGET:return source,None,None
        current=self.attempts(instance,algorithm,source,sources.get(source,[]))
        if current:return source,'retained_native_followup_under_primary_label',current
        if algorithm.startswith('boost_'):
            proof=self.boost(sources.get(source,[]))
            if proof:return source,'retained_primary_native_boost',proof
        alternatives=[]
        for candidate,wrappers in sources.items():
            if candidate==source:continue
            proof=self.attempts(instance,algorithm,candidate,wrappers)
            if proof:alternatives.append((candidate,proof))
        if len(alternatives)>1:raise ValueError('Multiple proven native alternatives require explicit curation: '+str((instance['campaign'],instance['case'],algorithm)))
        if alternatives:return alternatives[0][0],'recovered_native_alternative',alternatives[0][1]
        return None,'current_native_contract_gap',dict(historical_source=source,expected_contract=EXPECTED[algorithm],reason='Selected primary is pre-native or missing; no complete proven native alternative. Historical outcomes retained in historical mode.')
