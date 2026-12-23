"""Makes an exported ONNX file readable by older OpenCV versions, as on a Raspberry with Debian Bookworm (OpenCV 4.6):
newer PyTorch versions write "Identity" nodes (a value passed on unchanged) that OpenCV 4.6 refuses ("ERROR during
processing node ... [Identity]"). They are taken out; what the network computes does not change.

portable() goes further, for Debian 11 (OpenCV 4.5.1), which has no HardSigmoid at all.

    python ml/onnx_tidy.py model.onnx [more.onnx ...]
"""
import sys


def without_identities(path):
    """Takes the Identity nodes out of the ONNX file at `path` (rewritten in place). -> how many were taken out."""
    import onnx
    from onnx import numpy_helper

    model = onnx.load(path)
    graph = model.graph
    initializers = {init.name: init for init in graph.initializer}
    outputs = {o.name for o in graph.output}
    removed = 0
    for node in [n for n in graph.node if n.op_type == "Identity"]:
        source, target = node.input[0], node.output[0]
        graph.node.remove(node)
        removed += 1
        if source in initializers:   # a constant passed on: the same constant under the new name
            copy = numpy_helper.from_array(numpy_helper.to_array(initializers[source]), target)
            graph.initializer.append(copy)
            initializers[target] = copy
            continue
        if target in outputs:   # the network's output: the node that made the value now writes it under that name
            for other in graph.node:
                for i, name in enumerate(other.output):
                    if name == source:
                        other.output[i] = target
                for i, name in enumerate(other.input):
                    if name == source:
                        other.input[i] = target
            continue
        for other in graph.node:   # everywhere else: read the value it came from
            for i, name in enumerate(other.input):
                if name == target:
                    other.input[i] = source
    if removed:
        onnx.checker.check_model(model)
        onnx.save(model, path)
    return removed


def portable(src, dst):
    """`src` written to `dst` (may be the same file) in a form OpenCV 4.5.1 reads too: every HardSigmoid as Add 3, Clip 0..6
    and Mul 1/6, with Clip's limits as attributes (4.5.1 does not read them as inputs), which needs opset 10. Same results.
    Only a file with a HardSigmoid is relabelled, and only one made of the base model's operations: others (Softmax before 13)
    mean something else at opset 10 while passing the checker."""
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper

    model = onnx.load(src)
    graph = model.graph
    old = any(node.op_type == "HardSigmoid" for node in graph.node)
    if old:
        others = {n.op_type for n in graph.node} - {"Add", "Clip", "Conv", "Flatten", "Gemm", "GlobalAveragePool", "HardSigmoid", "Mul", "Relu"}
        if others:
            raise ValueError("not rewritten for opset 10, these may mean something else there: %s" % ", ".join(sorted(others)))
    nodes = []
    for node in graph.node:
        if node.op_type != "HardSigmoid":
            nodes.append(node)
            continue
        given = {a.name: a.f for a in node.attribute}   # ONNX's own defaults: alpha 0.2, beta 0.5
        if abs(given.get("alpha", 0.2) - 1 / 6) > 1e-6 or given.get("beta", 0.5) != 0.5:
            raise ValueError("%s: a HardSigmoid other than PyTorch's (x + 3) / 6" % node.name)
        source, target = node.input[0], node.output[0]
        nodes += [helper.make_node("Add", [source, "hardsigmoid_three"], [target + "_add"]),
                  helper.make_node("Clip", [target + "_add"], [target + "_clip"], min=0.0, max=6.0),
                  helper.make_node("Mul", [target + "_clip", "hardsigmoid_sixth"], [target])]
    if old:
        graph.initializer.extend([numpy_helper.from_array(np.array([value], np.float32), name)
                                  for name, value in (("hardsigmoid_three", 3.0), ("hardsigmoid_sixth", 1 / 6))])
        del graph.node[:]
        graph.node.extend(nodes)
        model.opset_import[0].version = 10
    onnx.checker.check_model(model, full_check=True)   # refuses a node opset 10 does not have in that shape
    onnx.save(model, dst)


if __name__ == "__main__":
    for file in sys.argv[1:]:
        print("%s: %d Identity node(s) taken out" % (file, without_identities(file)))
        portable(file, file)
