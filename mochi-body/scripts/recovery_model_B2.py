"""Proposed recovery REQUEST contract, not implemented charger/safety hardware.

Approval from a future pack document is never derived from remote commands or
the measured protected terminal alone. A request does not simulate cell current.
"""


class RecoveryContract:
    def __init__(self,deadline_s,pack_evidence=False):
        self.deadline=deadline_s;self.pack_evidence=pack_evidence
        self.state='WAIT_LOCAL';self.off_seen=False;self.last_on=True
        self.started=None;self.last_time=None

    def tick(self,t,*,power=True,usb=True,thermal=True,ntc=True,hardware_health=True,
             local_on=False,remote_request=False,completed=False):
        assert self.last_time is None or t>=self.last_time
        self.last_time=t
        if not power:
            self.state='WAIT_LOCAL';self.off_seen=False;self.last_on=True;self.started=None
            return self.output(False)
        physical_health=thermal and ntc and hardware_health
        edge=self.off_seen and local_on and not self.last_on
        if self.state=='LOCKOUT':
            # This requires a powered observation. A power loss itself cannot
            # create an OFF observation or allow a held-ON restart.
            if not usb and not local_on and physical_health:
                self.state='WAIT_LOCAL';self.off_seen=True
        elif self.state=='RECOVERY_REQUEST':
            if not usb or not physical_health or not self.pack_evidence or t-self.started>=self.deadline:
                self.state='LOCKOUT';self.off_seen=False
            elif not local_on or completed:
                self.state='WAIT_LOCAL';self.off_seen=False
        elif self.state=='WAIT_LOCAL':
            if not local_on:self.off_seen=True
            if edge:
                self.off_seen=False
                if usb and physical_health and self.pack_evidence:
                    self.state='RECOVERY_REQUEST';self.started=t
        # remote_request intentionally carries no authorization; it may only
        # be an application intent at a higher layer, never a physical edge.
        self.last_on=local_on
        request=(self.state=='RECOVERY_REQUEST' and local_on and usb and physical_health and self.pack_evidence)
        return self.output(request)

    def output(self,request):
        return dict(state=self.state,recovery_request=request,run_request=False,
                    hardware_CE=None,scope='request-only; no hardware/current/cell model')
