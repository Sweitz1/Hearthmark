"""Runs AIpparel inside its own Python environment (started by aipparel.py; not imported by the app).

    python aipparel_runner.py CODE_DIR MODELS_DIR JOB.json OUT_DIR [--convert]

It follows the authors' scripts/inference.py (github.com/georgeNakayama/AIpparel-Code, MIT), with
three changes so it fits an 8 GB graphics card: the weights are read in bfloat16 straight from disk,
the language model's layers are stored in 4-bit (bitsandbytes NF4) on the card, and the heads that
draw the pattern stay in full bfloat16. --convert turns the 27 GB float32 download into a 13.6 GB
bfloat16 file once; nothing else is changed.
"""
import glob
import json
import os
import sys


def convert(src, dst):
    import torch
    sd = torch.load(src, map_location="cpu", mmap=True, weights_only=True)
    out = {k: (v.to(torch.bfloat16) if v.is_floating_point() else v) for k, v in sd.items()}
    torch.save(out, dst + ".part")
    os.replace(dst + ".part", dst)
    print("CONVERTED %d tensors" % len(out), flush=True)


def quantize_layers(model, torch):
    import bitsandbytes as bnb
    n = 0
    for name, mod in list(model.named_modules()):
        if ".layers." not in name:
            continue
        for cname, child in list(mod.named_children()):
            if type(child) is torch.nn.Linear:
                q = bnb.nn.Linear4bit(child.in_features, child.out_features, bias=child.bias is not None,
                                      compute_dtype=torch.bfloat16, quant_type="nf4")
                q.weight = bnb.nn.Params4bit(child.weight.data.contiguous(), requires_grad=False, quant_type="nf4")
                if child.bias is not None:
                    q.bias = torch.nn.Parameter(child.bias.data, requires_grad=False)
                setattr(mod, cname, q)
                n += 1
    return n


def main(argv):
    code, models, job, out_dir = argv[1:5]
    if "--convert" in argv:
        return convert(os.path.join(models, "aipparel_pretrained.pth"), os.path.join(models, "aipparel_bf16.pth"))
    sys.path.insert(0, code)
    os.chdir(code)
    import torch
    import transformers
    from functools import partial
    from hydra import compose, initialize_config_dir
    import hydra
    from torch.utils.data import DataLoader
    from models.aipparel_model import AIpparelForCausalLM
    from models.llava import conversation as conversation_lib
    from data.data_wrappers.collate_fns import collate_fn
    from data.datasets.inference_dataset import InferenceDataset
    from data.datasets.utils import DEFAULT_IM_END_TOKEN, DEFAULT_IM_START_TOKEN
    from trainers.utils import dict_to_cuda, dict_to_cpu, dict_to_dtype

    with initialize_config_dir(config_dir=os.path.join(code, "configs"), version_base=None):
        cfg = compose(config_name="aipparel_inference")
    llava = os.path.join(models, "llava-v1.5-7b")
    clip = os.path.join(models, "clip-vit-large-patch14")
    print("STEP Reading the request", flush=True)
    tokenizer = transformers.AutoTokenizer.from_pretrained(llava, model_max_length=cfg.model_max_length,
                                                           padding_side="right", use_fast=False)
    dataset = InferenceDataset(inference_json=job, vision_tower=clip, image_size=224,
                               garment_tokenizer=hydra.utils.instantiate(cfg.garment_tokenizer),
                               panel_classification=os.path.join(code, cfg.panel_classification))
    tokenizer.pad_token = tokenizer.unk_token
    new = dataset.get_all_token_names()
    tokenizer.add_tokens(new)
    dataset.set_token_indices({t: tokenizer(t, add_special_tokens=False).input_ids[0] for t in new})
    if cfg.model.use_mm_start_end:
        tokenizer.add_tokens([DEFAULT_IM_START_TOKEN, DEFAULT_IM_END_TOKEN], special_tokens=True)
    dt = torch.bfloat16
    print("STEP Loading the model (a few minutes)", flush=True)
    model = AIpparelForCausalLM.from_pretrained(
        llava, torch_dtype=dt, low_cpu_mem_usage=True, **cfg.model, vision_tower=clip,
        panel_edge_indices=dataset.panel_edge_type_indices, gt_stats=dataset.gt_stats)
    model.config.eos_token_id = tokenizer.eos_token_id
    model.config.bos_token_id = tokenizer.bos_token_id
    model.config.pad_token_id = tokenizer.pad_token_id
    model.get_model().initialize_vision_modules(model.get_model().config)
    model.get_model().get_vision_tower().to(dtype=dt)
    model.resize_token_embeddings(len(tokenizer))
    for p in model.parameters():
        p.requires_grad = False
    conversation_lib.default_conversation = conversation_lib.conv_templates[cfg.conv_type]
    weights = os.path.join(models, "aipparel_bf16.pth")
    if not os.path.exists(weights):
        weights = os.path.join(models, "aipparel_pretrained.pth")
    sd = torch.load(weights, map_location="cpu", mmap=True, weights_only=True)
    missing, unexpected = model.load_state_dict(sd, strict=False)
    print("INFO weights: %d missing, %d unused" % (len(missing), len(unexpected)), flush=True)
    del sd
    free = torch.cuda.mem_get_info()[1] / 2 ** 30 if torch.cuda.is_available() else 0
    if free < 15:
        print("INFO 4-bit layers: %d (graphics card has %.1f GB)" % (quantize_layers(model, torch), free), flush=True)
    model = model.to("cuda")
    model.eval()
    loader = DataLoader(dataset, batch_size=1, shuffle=False, num_workers=0,
                        collate_fn=partial(collate_fn, tokenizer=tokenizer, conv_type=cfg.conv_type,
                                           use_mm_start_end=cfg.model.use_mm_start_end, local_rank=0,
                                           generation_only=True))
    os.makedirs(out_dir, exist_ok=True)
    for i, d in enumerate(loader):
        print("STEP Drawing the pattern (%d of %d)" % (i + 1, len(dataset)), flush=True)
        torch.cuda.empty_cache()
        d = dict_to_cuda(d)
        d = dict_to_dtype(d, dt, ["images_clip", "param_targets", "param_target_endpoints",
                                  "param_target_transformations", "questions_pattern_endpoints",
                                  "questions_pattern_transformations"])
        with torch.inference_mode():
            o = model.evaluate(d["images_clip"], d["question_ids"], d["question_attention_masks"],
                               endpoints=d["questions_pattern_endpoints"],
                               endpoints_mask=d["questions_pattern_endpoints_mask"],
                               transformations=d["questions_pattern_transformations"],
                               transformations_mask=d["questions_pattern_transformations_mask"],
                               max_new_tokens=2100)
        o = dict_to_dtype(dict_to_cpu(o), torch.float32)
        o["input_mask"] = torch.arange(o["output_ids"].shape[1]).reshape(1, -1) >= d["question_ids"].shape[1]
        text, patterns, _ = dataset.decode(o, tokenizer)
        sub = os.path.join(out_dir, "sample_%d" % i)
        os.makedirs(sub, exist_ok=True)
        patterns.serialize(sub, spec_only=False, with_3d=False, with_text=False, view_ids=False,
                           to_subfolder=False, tag="_pred")
        with open(os.path.join(sub, "output.txt"), "w") as f:
            f.write("Question: %s\nOutput Text: %s\n" % (d["questions_list"][0], text))
        for spec in glob.glob(os.path.join(sub, "*_specification.json")):
            print("RESULT " + spec, flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main(sys.argv)
