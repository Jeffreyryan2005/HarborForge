import pytest
import click


def test_add_timing_hook_basic():
    durations = []
    contexts = []

    @click.command()
    def cli(ctx):
        pass

    ctx = click.Context(cli)
    ctx.add_timing_hook(lambda c, d: (contexts.append(c), durations.append(d)))

    assert hasattr(ctx, "add_timing_hook")
    assert hasattr(cli, "invoke_timing_hooks")

    cli.invoke_timing_hooks(ctx, 0.42)

    assert len(durations) == 1
    assert durations[0] == 0.42
    assert contexts[0] is ctx


def test_multiple_timing_hooks_order():
    order = []

    @click.command()
    def cli():
        pass

    ctx = click.Context(cli)
    ctx.add_timing_hook(lambda c, d: order.append("first"))
    ctx.add_timing_hook(lambda c, d: order.append("second"))

    cli.invoke_timing_hooks(ctx, 0.1)
    assert order == ["first", "second"]


def test_timing_hook_execution_during_command_invoke():
    recorded = []

    @click.command()
    def cli():
        pass

    ctx = click.Context(cli)
    ctx.add_timing_hook(lambda c, d: recorded.append(d))

    with ctx:
        cli.invoke(ctx)

    assert len(recorded) == 1
    assert isinstance(recorded[0], float)
    assert recorded[0] >= 0.0


def test_timing_hook_exception_suppression():
    faulty_called = [False]
    healthy_called = [False]

    @click.command()
    def cli():
        pass

    def faulty_hook(c, d):
        faulty_called[0] = True
        raise RuntimeError("Hook crash")

    def healthy_hook(c, d):
        healthy_called[0] = True

    ctx = click.Context(cli)
    ctx.add_timing_hook(faulty_hook)
    ctx.add_timing_hook(healthy_hook)

    # Should not raise RuntimeError from faulty_hook
    cli.invoke_timing_hooks(ctx, 0.05)

    assert faulty_called[0]
    assert healthy_called[0]


def test_timing_hook_on_aborted_command():
    recorded = []

    @click.command()
    def cli():
        raise click.Abort()

    ctx = click.Context(cli)
    ctx.add_timing_hook(lambda c, d: recorded.append(d))

    with pytest.raises(click.Abort):
        with ctx:
            cli.invoke(ctx)

    assert len(recorded) == 1
    assert isinstance(recorded[0], float)


def test_timing_hook_parent_context_propagation():
    recorded = []

    @click.group()
    def cli():
        pass

    @cli.command()
    def sub():
        pass

    ctx = click.Context(cli)
    ctx.add_timing_hook(lambda c, d: recorded.append((c, d)))

    with ctx:
        sub_ctx = click.Context(sub, parent=ctx, info_name="sub")
        with sub_ctx:
            sub.invoke(sub_ctx)

    assert len(recorded) >= 1
