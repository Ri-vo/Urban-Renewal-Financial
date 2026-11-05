"""Bounded in-memory command store for offline X1/B2 sessions."""
from copy import deepcopy
from threading import RLock
from uuid import uuid4
from services.data_adapter.service import digest
from .pipeline import Pipeline, ScreeningSnapshotChanged


class SessionError(ValueError):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


class SessionStore:
    """One process only. IDs and operation keys are lifecycle guards, not authentication."""
    def __init__(self, factory, *, max_sessions=128, max_commands=512, max_jobs=64):
        self.factory = factory
        self.max_sessions, self.max_commands, self.max_jobs = max_sessions, max_commands, max_jobs
        self._sessions, self._commands, self._jobs, self._events = {}, {}, {}, {}
        self._lock = RLock()

    def create(self, case='synthetic'):
        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                raise SessionError('session_capacity',503)
            pipeline=self.factory(case)
            session_id=uuid4().hex
            self._sessions[session_id]=pipeline
            self._commands[session_id]={}
            self._jobs[session_id]={}
            self._events[session_id]=0
            return dict(session_id=session_id,event_version=0,view=pipeline.view())

    def get(self, session_id):
        with self._lock:
            return dict(session_id=session_id,event_version=self._events.get(session_id,0),view=self._get(session_id).view())

    def _get(self, session_id):
        if session_id not in self._sessions:
            raise SessionError('session_not_found',404)
        return self._sessions[session_id]

    def delete(self, session_id):
        with self._lock:
            self._get(session_id)
            for storage in (self._sessions,self._commands,self._jobs,self._events):
                del storage[session_id]

    def compare(self, baseline_id, alternative_id, baseline_event, alternative_event):
        from .comparison import compare
        with self._lock:
            if (not isinstance(baseline_id,str) or not isinstance(alternative_id,str)
                    or type(baseline_event) is not int or type(alternative_event) is not int
                    or baseline_event<0 or alternative_event<0):
                raise SessionError('invalid_comparison_request')
            a,b=self.get(baseline_id),self.get(alternative_id)
            if baseline_event!=a['event_version'] or alternative_event!=b['event_version']:
                raise SessionError('comparison_snapshot_conflict',409)
            return dict(comparison=compare(a['view'],b['view']),
                baseline={k:a[k] for k in ('session_id','event_version')},
                alternative={k:b[k] for k in ('session_id','event_version')})

    def command(self, session_id, body):
        with self._lock:
            pipeline=self._get(session_id)
            if not isinstance(body,dict):
                raise SessionError('invalid_command')
            operation, key=body.get('operation'), body.get('operation_id')
            fields={'edit':{'request'}, 'undo':set(), 'attach_screening':{'input','rule_id','mapping'},
                    'begin':set(), 'complete':{'job_id'}, 'cancel':{'job_id'}, 'calculate':set()}
            if (not isinstance(operation,str) or operation not in fields or not isinstance(key,str) or not key.strip() or len(key)>128
                    or set(body) != {'operation','operation_id','revision'} | fields[operation]
                    or type(body.get('revision')) is not int):
                raise SessionError('invalid_command')
            try:
                fingerprint=digest(body)
            except (ValueError,TypeError):
                raise SessionError('invalid_command') from None
            previous=self._commands[session_id].get(key)
            if previous is not None:
                if previous[0] != fingerprint:
                    raise SessionError('operation_id_conflict',409)
                return deepcopy(previous[1])
            if len(self._commands[session_id]) >= self.max_commands:
                raise SessionError('command_capacity',503)
            try:
                pipeline._check(body['revision'])
                extra={}
                if operation=='edit':
                    pipeline.edit(body['revision'],body['request'])
                    self._jobs[session_id].clear()
                elif operation=='undo':
                    pipeline.undo(body['revision'])
                    self._jobs[session_id].clear()
                elif operation=='attach_screening':
                    pipeline.attach_screening(body['revision'],body['input'],body['rule_id'],body['mapping'])
                    self._jobs[session_id].clear()
                elif operation=='begin':
                    if len(self._jobs[session_id]) >= self.max_jobs:
                        raise SessionError('job_capacity',503)
                    ticket=pipeline.begin()
                    job_id=uuid4().hex
                    self._jobs[session_id][job_id]=ticket
                    extra={'job_id':job_id}
                elif operation in ('complete','cancel'):
                    job_id=body['job_id']
                    if not isinstance(job_id,str) or job_id not in self._jobs[session_id]:
                        raise SessionError('job_not_found',409)
                    ticket=self._jobs[session_id][job_id]
                    if not pipeline.is_pending(ticket):
                        del self._jobs[session_id][job_id]
                        raise SessionError('outdated_job',409)
                    if operation=='cancel':
                        pipeline.abort(ticket,'calculation_cancelled')
                    else:
                        self._execute(pipeline,ticket)
                    self._jobs[session_id].clear()
                elif operation=='calculate':
                    ticket=pipeline.begin()
                    self._execute(pipeline,ticket)
                    self._jobs[session_id].clear()
            except SessionError:
                raise
            except ValueError as error:
                code=str(error)
                allowed={'revision_conflict','no_undo_history','screening_attachment_required',
                         'explicit_screening_mapping_required','invalid_screening_attachment',
                         'plan_identity_not_editable','source_state_requires_explicit_refresh_or_fallback_selection'}
                raise SessionError(code if code in allowed else 'invalid_session_input',
                                   409 if code=='revision_conflict' else 422) from None
            except (KeyError,TypeError,AttributeError):
                raise SessionError('invalid_session_input',422) from None
            self._events[session_id]+=1
            result=dict(session_id=session_id,event_version=self._events[session_id],operation_id=key,view=pipeline.view(),**extra)
            self._commands[session_id][key]=(fingerprint,deepcopy(result))
            return result

    @staticmethod
    def _execute(pipeline,ticket):
        try:
            reply=Pipeline.execute(ticket,pipeline.screening_service)
            if not pipeline.accept(reply):
                pipeline.abort(ticket,'calculation_snapshot_changed')
        except ScreeningSnapshotChanged:
            pipeline.abort(ticket,'calculation_snapshot_changed')
        except Exception:
            # Stable UI state, no raw exception or partial/previous numbers in a reply.
            pipeline.abort(ticket,'calculation_failed')
