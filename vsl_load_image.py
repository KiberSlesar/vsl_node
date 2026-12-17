import os

import folder_paths


def _stem(path):
    """File name without directory and without extension."""
    return os.path.splitext(os.path.basename(str(path or "")))[0]


class VSLLoadImage:
    DESCRIPTION = (
        "Same as the core Load Image node, plus a STRING output with the selected "
        "file name without its extension (no folder, no .png/.jpg)."
    )

    @classmethod
    def INPUT_TYPES(cls):
        input_dir = folder_paths.get_input_directory()
        files = [f for f in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, f))]
        files = folder_paths.filter_files_content_types(files, ["image"])
        return {
            "required": {
                "image": (sorted(files), {"image_upload": True}),
            }
        }

    CATEGORY = "VSL/Image"
    RETURN_TYPES = ("IMAGE", "MASK", "STRING")
    RETURN_NAMES = ("IMAGE", "MASK", "filename")
    OUTPUT_TOOLTIPS = (
        "The loaded image.",
        "The image's alpha channel as a mask (empty if the image has no alpha).",
        "Selected file name without extension.",
    )
    FUNCTION = "load_image"

    def load_image(self, image):
        import nodes as comfy_nodes

        image_tensor, mask_tensor = comfy_nodes.LoadImage().load_image(image)
        image_path = folder_paths.get_annotated_filepath(image)
        return (image_tensor, mask_tensor, _stem(image_path))

    @classmethod
    def IS_CHANGED(cls, image):
        import nodes as comfy_nodes

        return comfy_nodes.LoadImage.IS_CHANGED(image)

    @classmethod
    def VALIDATE_INPUTS(cls, image):
        import nodes as comfy_nodes

        return comfy_nodes.LoadImage.VALIDATE_INPUTS(image)


NODE_CLASS_MAPPINGS = {"vsl_load_image": VSLLoadImage}
NODE_DISPLAY_NAME_MAPPINGS = {"vsl_load_image": "VSL Load Image (filename)"}
