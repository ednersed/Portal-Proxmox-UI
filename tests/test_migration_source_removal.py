"""Destroying the source guest is a delete, whichever route asks for it.

Both migration paths take a `remove_source` flag that destroys the original once the copy
lands, and both authorized the whole request as a migration. The distinction matters
because vm.delete is deliberately absent from the inherit_role permission set (rbac.py):
a VM-ACL user holds vm.migrate and never vm.delete. So the migration path was the way
around that - copy the guest somewhere, tick the box, and the original is gone.

Aikido ai_pentest 700489002. MK
"""

import pytest

from pegaprox.utils.rbac import ACL_INHERITED_VM_PERMISSIONS


def test_vm_delete_is_not_something_an_acl_confers():
    """The premise: if inherit_role already granted vm.delete, none of this would matter."""
    assert 'vm.delete' not in ACL_INHERITED_VM_PERMISSIONS


